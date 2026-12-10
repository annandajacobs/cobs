"""Compras parceladas.

A compra guarda o valor total e identifica a origem; cada parcela é uma
despesa comum, pendente, com vencimento mensal a partir da primeira data
(mesmo dia do mês, limitado ao último dia em meses mais curtos). Os centavos
que sobram da divisão vão para as primeiras parcelas, de modo que a soma das
parcelas é sempre exatamente o valor total.

O total nunca entra em saldos ou relatórios: só as parcelas, uma a uma, quando
pagas (saldo atual) ou previstas (saldo previsto e orçamentos do mês).
"""

from django.core.exceptions import ValidationError
from django.db import transaction as db

from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from .models import InstallmentPurchase

Status = Transaction.Status


def create_purchase(*, user, **data):
    purchase = InstallmentPurchase(user=user, **data)
    purchase.full_clean(validate_constraints=False)
    amounts = schedule.split_amount(purchase.total_amount, purchase.installment_count)
    if amounts[-1] <= 0:
        raise ValidationError(
            {
                "total_amount": (
                    "O valor total deve permitir ao menos R$ 0,01 por parcela."
                )
            }
        )
    with db.atomic():
        purchase.save()
        for number, amount in enumerate(amounts, start=1):
            due = schedule.add_months(purchase.first_due_date, number - 1)
            transactions.create_transaction(
                user=user,
                account=purchase.account,
                category=purchase.category,
                type=Transaction.Type.EXPENSE,
                description=(
                    f"{purchase.description} ({number}/{purchase.installment_count})"
                ),
                amount=amount,
                transaction_date=schedule.local_noon(due),
                status=Status.PENDING,
                installment_purchase=purchase,
                installment_number=number,
            )
    return purchase


def cancel_purchase(*, purchase):
    """Cancela as parcelas ainda pendentes; as pagas continuam no histórico."""
    with db.atomic():
        purchase = InstallmentPurchase.objects.select_for_update().get(pk=purchase.pk)
        return purchase.installments.filter(status=Status.PENDING).update(
            status=Status.CANCELLED
        )


def delete_purchase(*, purchase):
    """Exclui a compra e as parcelas, desde que nenhuma tenha sido paga."""
    with db.atomic():
        purchase = InstallmentPurchase.objects.select_for_update().get(pk=purchase.pk)
        if purchase.installments.filter(status=Status.PAID).exists():
            raise ValidationError(
                "Esta compra possui parcelas pagas. Cancele as parcelas restantes."
            )
        purchase.delete()
