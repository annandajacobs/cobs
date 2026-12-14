"""Faturas de cartão de crédito.

A fatura não é um registro: é o conjunto de despesas e estornos do cartão com o
mesmo `invoice_month` (mês em que ela fecha), menos os pagamentos que apontam
para esse mês. Como o mês fica gravado em cada compra, mudar o dia de
fechamento do cartão só vale para compras novas.

Situação da fatura:
- aberta: ainda recebe compras (hoje <= fechamento);
- fechada: fechou e aguarda o vencimento;
- vencida: passou do vencimento e ainda há valor a pagar;
- paga: os pagamentos cobrem o total.

Pagar a fatura é uma transferência de uma conta para o cartão (nunca uma
despesa: a compra já foi contada quando foi feita, então nada é contado duas
vezes). Pagar quita o valor restante inteiro e dá as compras pendentes da
fatura (como parcelas) por realizadas.
"""

import re
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.db.models import Case, Count, F, Sum, When
from django.utils import timezone

from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from .models import Account

ZERO = Decimal("0.00")
Type = Transaction.Type
Status = Transaction.Status

OPEN, CLOSED, OVERDUE, PAID = "open", "closed", "overdue", "paid"
STATUSES = [
    (OPEN, "Aberta"),
    (CLOSED, "Fechada"),
    (OVERDUE, "Vencida"),
    (PAID, "Paga"),
]

NOT_A_CARD = "Esta conta não é um cartão de crédito."
NOTHING_TO_PAY = "Esta fatura não tem valor a pagar."
PAY_WITH_ACCOUNT = "Pague a fatura com uma conta, não com outro cartão."
INVALID_MONTH = "Informe o mês da fatura no formato AAAA-MM."

# Estornos entram com sinal negativo: reduzem a fatura.
NET_AMOUNT = Case(When(type=Type.REFUND, then=-F("amount")), default=F("amount"))


def parse_month(value):
    match = re.fullmatch(r"(\d{4})-(\d{2})", value)
    if not match or not 1 <= int(match[2]) <= 12:
        raise ValidationError(INVALID_MONTH)
    return date(int(match[1]), int(match[2]), 1)


def _charges(card):
    return Transaction.objects.filter(
        account=card,
        type__in=[Type.EXPENSE, Type.REFUND],
        status__in=Transaction.EFFECTIVE_STATUSES,
        invoice_month__isnull=False,
    )


def _payments(card):
    return Transaction.objects.filter(
        destination_account=card,
        type=Type.TRANSFER,
        status=Status.PAID,
        invoice_month__isnull=False,
    )


def _build(card, month, total, charges_count, paid, today):
    closing = schedule.closing_date(month, card.closing_day)
    due = schedule.due_date(month, card.closing_day, card.due_day)
    remaining = max(total - paid, ZERO)
    if total > 0 and remaining == 0:
        status = PAID
    elif today <= closing:
        status = OPEN
    elif remaining > 0 and today > due:
        status = OVERDUE
    else:
        status = CLOSED
    return {
        "month": month,
        "closing_date": closing,
        "due_date": due,
        "total": total,
        "paid_amount": paid,
        "remaining": remaining,
        "charges_count": charges_count,
        "status": status,
    }


def invoices_of(card):
    """Faturas com movimento, da mais recente para a mais antiga.

    A fatura aberta do mês atual aparece mesmo sem compras.
    """
    today = timezone.localdate()
    totals = {
        row["invoice_month"]: row
        for row in _charges(card)
        .values("invoice_month")
        .annotate(total=Sum(NET_AMOUNT), count=Count("id"))
        .order_by()
    }
    payments = {
        row["invoice_month"]: row["total"]
        for row in _payments(card)
        .values("invoice_month")
        .annotate(total=Sum("amount"))
        .order_by()
    }
    months = {*totals, *payments}
    months.add(schedule.invoice_month(today, card.closing_day))
    return [
        _build(
            card,
            month,
            totals.get(month, {}).get("total", ZERO),
            totals.get(month, {}).get("count", 0),
            payments.get(month, ZERO),
            today,
        )
        for month in sorted(months, reverse=True)
    ]


def invoice_of(card, month):
    """Uma fatura, com as compras e os pagamentos que a compõem."""
    totals = (
        _charges(card)
        .filter(invoice_month=month)
        .aggregate(total=Sum(NET_AMOUNT, default=ZERO), count=Count("id"))
    )
    paid = (
        _payments(card)
        .filter(invoice_month=month)
        .aggregate(total=Sum("amount", default=ZERO))["total"]
    )
    return _build(
        card, month, totals["total"], totals["count"], paid, timezone.localdate()
    )


def charges_of(card, month):
    return (
        _charges(card)
        .filter(invoice_month=month)
        .select_related("account", "category")
        .order_by("transaction_date", "id")
    )


def payments_of(card, month):
    return (
        _payments(card)
        .filter(invoice_month=month)
        .select_related("account", "destination_account")
        .order_by("transaction_date", "id")
    )


def pay_invoice(*, card, month, from_account, payment_date):
    """Quita o valor restante da fatura com uma transferência da conta.

    O cartão é bloqueado durante a operação: dois pagamentos simultâneos não
    pagam a mesma fatura duas vezes.
    """
    if not card.is_card:
        raise ValidationError(NOT_A_CARD)
    if from_account.is_card:
        raise ValidationError({"account": PAY_WITH_ACCOUNT})
    with db.atomic():
        Account.objects.select_for_update().get(pk=card.pk)
        remaining = invoice_of(card, month)["remaining"]
        if remaining <= 0:
            raise ValidationError(NOTHING_TO_PAY)
        payment = transactions.create_transaction(
            user=card.user,
            account=from_account,
            destination_account=card,
            type=Type.TRANSFER,
            amount=remaining,
            description=f"Fatura {card.name} {month:%m/%Y}",
            transaction_date=payment_date,
            status=Status.PAID,
            invoice_month=month,
        )
        # Fatura quitada: as compras que ainda constavam como pendentes
        # (parcelas, por exemplo) passam a realizadas.
        Transaction.objects.filter(
            account=card,
            invoice_month=month,
            type__in=[Type.EXPENSE, Type.REFUND],
            status=Status.PENDING,
        ).update(status=Status.PAID, updated_at=timezone.now())
    return payment
