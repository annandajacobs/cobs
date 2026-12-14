"""Consumo de orçamentos, sempre calculado a partir das movimentações.

Regras de cálculo (mês no fuso local, como no dashboard):

- Gasto: despesas *realizadas* do mês (da categoria, ou todas no orçamento
  geral). Transferências não são gasto.
- Comprometido: despesas *pendentes* do mês (agendadas, recorrentes ou
  parcelas a vencer). Mostrado à parte, como previsão.
- Canceladas não contam: não houve saída de dinheiro.
- Estornos devolvem limite no mês em que o dinheiro volta, na categoria da
  compra original (realizados no gasto, pendentes no comprometido).
- Disponível: limite − gasto (negativo quando o limite foi ultrapassado).
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum

from config.schedule import add_months
from reports.selectors import (
    NET_SPENDING,
    SPENDING_TYPES,
    current_month,
    period,
)
from transactions.models import Transaction

from .models import Budget

ZERO = Decimal("0.00")
WARNING_PERCENTAGE = 80


class Level:
    OK = "ok"
    WARNING = "warning"  # a partir de 80% do limite
    EXCEEDED = "exceeded"  # acima do limite

    CHOICES = [
        (OK, "Dentro do limite"),
        (WARNING, "Próximo do limite"),
        (EXCEEDED, "Limite ultrapassado"),
    ]


def level(percentage):
    if percentage > 100:
        return Level.EXCEEDED
    if percentage >= WARNING_PERCENTAGE:
        return Level.WARNING
    return Level.OK


def _percentage(value, limit):
    return round(float(value / limit * 100), 1)


def _expenses(user, month, status):
    """Total de despesas do mês por categoria (chave None = sem categoria)."""
    rows = (
        period(user, month, add_months(month, 1))
        .filter(type__in=SPENDING_TYPES, status=status)
        .values("category_id")
        .annotate(total=Sum(NET_SPENDING))
        .order_by()
    )
    return {row["category_id"]: row["total"] for row in rows}


def attach_consumption(budgets):
    """Preenche os indicadores de consumo de cada orçamento."""
    by_month = defaultdict(list)
    for budget in budgets:
        by_month[budget.month].append(budget)

    for month, items in by_month.items():
        user = items[0].user
        paid = _expenses(user, month, Transaction.Status.PAID)
        pending = _expenses(user, month, Transaction.Status.PENDING)
        for budget in items:
            if budget.category_id is None:
                spent = sum(paid.values(), ZERO)
                committed = sum(pending.values(), ZERO)
            else:
                spent = paid.get(budget.category_id, ZERO)
                committed = pending.get(budget.category_id, ZERO)
            budget.spent = spent
            budget.committed = committed
            budget.available = budget.amount - spent
            budget.percentage = _percentage(spent, budget.amount)
            budget.projected_percentage = _percentage(spent + committed, budget.amount)
            budget.level = level(budget.percentage)
            budget.projected_level = level(budget.projected_percentage)
    return budgets


def budgets_for(user, month=None):
    """Orçamentos do mês com consumo; o geral vem primeiro."""
    month = month or current_month()
    budgets = list(
        Budget.objects.filter(user=user, month=month)
        .select_related("category", "user")
        .order_by("category__name")
    )
    budgets.sort(key=lambda b: b.category_id is not None)
    return attach_consumption(budgets)
