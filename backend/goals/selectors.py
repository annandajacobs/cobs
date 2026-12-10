"""Consultas de metas, sempre limitadas ao usuário informado."""

from decimal import Decimal

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce

from .models import Goal, GoalContribution

MONEY = DecimalField(max_digits=16, decimal_places=2)


def goals_for(user):
    """Metas com o valor acumulado (soma de aportes e resgates)."""
    return Goal.objects.filter(user=user).annotate(
        accumulated=Coalesce(
            Sum("contributions__amount"), Value(Decimal("0")), output_field=MONEY
        )
    )


def accumulated(goal):
    return GoalContribution.objects.filter(goal=goal).aggregate(
        total=Sum("amount", default=Decimal("0"))
    )["total"]


def contributions_for(goal):
    return goal.contributions.select_related("transaction")
