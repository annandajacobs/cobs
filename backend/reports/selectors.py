"""Indicadores financeiros de um usuário.

Funções puras de leitura, usadas pelo dashboard e reutilizáveis como ferramentas
de um futuro agente. Todo mês é representado pelo seu primeiro dia e delimitado
no fuso configurado em TIME_ZONE. Transferências não são receita nem despesa.
"""

from datetime import date, datetime
from decimal import Decimal

from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from accounts.selectors import accounts_for
from transactions.models import Transaction

ZERO = Decimal("0.00")
INCOME = Transaction.Type.INCOME
EXPENSE = Transaction.Type.EXPENSE


def current_month():
    return timezone.localdate().replace(day=1)


def add_months(month, delta):
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def _period(user, start, end):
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
    totals = _period(user, month, add_months(month, 1)).aggregate(
        income=Sum("amount", filter=paid & Q(type=INCOME), default=ZERO),
        expense=Sum("amount", filter=paid & Q(type=EXPENSE), default=ZERO),
        pending_income=Sum("amount", filter=pending & Q(type=INCOME), default=ZERO),
        pending_expense=Sum("amount", filter=pending & Q(type=EXPENSE), default=ZERO),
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
        **_month_totals(user, month),
        "previous": _month_totals(user, add_months(month, -1)),
    }


def by_category(user, month=None, transaction_type=EXPENSE):
    """Totais realizados do mês por categoria, do maior para o menor."""
    month = month or current_month()
    rows = list(
        _period(user, month, add_months(month, 1))
        .filter(type=transaction_type, status=Transaction.Status.PAID)
        .values("category_id", "category__name", "category__color")
        .annotate(total=Sum("amount"))
        .order_by("-total", "category__name")
    )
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
                "percentage": round(float(row["total"] / grand_total * 100), 1),
            }
            for row in rows
        ],
    }


def monthly_evolution(user, months=6, until=None):
    """Receitas e despesas realizadas por mês, incluindo meses sem movimento."""
    until = until or current_month()
    start = add_months(until, 1 - months)
    rows = (
        _period(user, start, add_months(until, 1))
        .filter(status=Transaction.Status.PAID, type__in=[INCOME, EXPENSE])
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
        expense = totals.get((month, EXPENSE), ZERO)
        result.append(
            {
                "month": month,
                "income": income,
                "expense": expense,
                "net": income - expense,
            }
        )
    return result
