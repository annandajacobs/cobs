"""Indicadores financeiros de um usuário.

Funções puras de leitura, usadas pelo dashboard e reutilizáveis como ferramentas
de um futuro agente. Todo mês é representado pelo seu primeiro dia e delimitado
no fuso configurado em TIME_ZONE. Transferências não são receita nem despesa.

Estornos reduzem as despesas do mês em que o dinheiro volta (e da categoria da
compra original); o mês da compra permanece como aconteceu.
"""

from datetime import date, datetime
from decimal import Decimal

from django.db.models import Case, F, Q, Sum, When
from django.db.models.functions import TruncMonth
from django.utils import timezone

from accounts.selectors import accounts_for
from transactions.models import Transaction

ZERO = Decimal("0.00")
INCOME = Transaction.Type.INCOME
EXPENSE = Transaction.Type.EXPENSE
REFUND = Transaction.Type.REFUND
SPENDING_TYPES = [EXPENSE, REFUND]

# Despesa líquida: estornos entram com sinal negativo.
NET_SPENDING = Case(When(type=REFUND, then=-F("amount")), default=F("amount"))


def current_month():
    return timezone.localdate().replace(day=1)


def add_months(month, delta):
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def period(user, start, end):
    """Movimentações em [start, end), com datas no fuso local."""

    def midnight(day):
        return timezone.make_aware(datetime(day.year, day.month, day.day))

    return Transaction.objects.filter(
        user=user,
        transaction_date__gte=midnight(start),
        transaction_date__lt=midnight(end),
    )


def _month_totals(user, month):
    paid = Q(status=Transaction.Status.PAID)
    pending = Q(status=Transaction.Status.PENDING)
    totals = period(user, month, add_months(month, 1)).aggregate(
        income=Sum("amount", filter=paid & Q(type=INCOME), default=ZERO),
        expense=Sum(
            NET_SPENDING, filter=paid & Q(type__in=SPENDING_TYPES), default=ZERO
        ),
        refunds=Sum("amount", filter=paid & Q(type=REFUND), default=ZERO),
        pending_income=Sum("amount", filter=pending & Q(type=INCOME), default=ZERO),
        pending_expense=Sum(
            NET_SPENDING, filter=pending & Q(type__in=SPENDING_TYPES), default=ZERO
        ),
    )
    totals["net"] = totals["income"] - totals["expense"]
    return totals


def summary(user, month=None):
    month = month or current_month()
    balances = accounts_for(user).filter(is_active=True)
    return {
        "month": month,
        # Saldos consideram contas ativas e todo o histórico, não só o mês.
        "total_balance": sum((a.current_balance for a in balances), ZERO),
        "projected_balance": sum((a.projected_balance for a in balances), ZERO),
        # Parte do saldo reservada para metas e o que sobra para usar.
        "reserved_for_goals": sum((a.reserved_balance for a in balances), ZERO),
        "available_balance": sum((a.available_balance for a in balances), ZERO),
        **_month_totals(user, month),
        "previous": _month_totals(user, add_months(month, -1)),
    }


def by_category(user, month=None, transaction_type=EXPENSE):
    """Totais realizados do mês por categoria, do maior para o menor.

    Despesas já descontam os estornos do mês; uma categoria pode ficar
    negativa se recebeu de volta mais do que gastou no mês.
    """
    month = month or current_month()
    if transaction_type == EXPENSE:
        queryset = period(user, month, add_months(month, 1)).filter(
            type__in=SPENDING_TYPES
        )
        amount = NET_SPENDING
    else:
        queryset = period(user, month, add_months(month, 1)).filter(
            type=transaction_type
        )
        amount = F("amount")
    rows = [
        row
        for row in queryset.filter(status=Transaction.Status.PAID)
        .values("category_id", "category__name", "category__color")
        .annotate(total=Sum(amount))
        .order_by("-total", "category__name")
        if row["total"] != 0
    ]
    grand_total = sum((row["total"] for row in rows), ZERO)
    return {
        "month": month,
        "type": transaction_type,
        "total": grand_total,
        "categories": [
            {
                "category_id": row["category_id"],
                "name": row["category__name"] or "Sem categoria",
                "color": row["category__color"] or "#94a3b8",
                "total": row["total"],
                "percentage": (
                    round(float(row["total"] / grand_total * 100), 1)
                    if grand_total > 0
                    else 0.0
                ),
            }
            for row in rows
        ],
    }


def monthly_evolution(user, months=6, until=None):
    """Receitas e despesas realizadas por mês, incluindo meses sem movimento."""
    until = until or current_month()
    start = add_months(until, 1 - months)
    rows = (
        period(user, start, add_months(until, 1))
        .filter(status=Transaction.Status.PAID, type__in=[INCOME, *SPENDING_TYPES])
        .annotate(month=TruncMonth("transaction_date"))
        .values("month", "type")
        .annotate(total=Sum("amount"))
        .order_by()
    )
    totals = {
        (timezone.localtime(row["month"]).date(), row["type"]): row["total"]
        for row in rows
    }
    result = []
    for offset in range(months):
        month = add_months(start, offset)
        income = totals.get((month, INCOME), ZERO)
        expense = totals.get((month, EXPENSE), ZERO) - totals.get((month, REFUND), ZERO)
        result.append(
            {
                "month": month,
                "income": income,
                "expense": expense,
                "net": income - expense,
            }
        )
    return result
