from decimal import ROUND_UP, Decimal

from django.utils import timezone
from rest_framework import serializers

from accounts.models import Account
from accounts.selectors import accounts_for
from reports.serializers import money
from transactions.models import Transaction
from transactions.serializers import OwnedRelatedField

from . import selectors, services
from .models import Goal, GoalContribution

ZERO = Decimal("0.00")


class GoalSerializer(serializers.ModelSerializer):
    account = OwnedRelatedField(Account)
    account_name = serializers.CharField(
        source="account.name", read_only=True, default=None
    )
    accumulated = money(read_only=True)
    account_shortfall = serializers.SerializerMethodField()
    remaining = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()
    monthly_needed = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Goal
        fields = [
            "id",
            "name",
            "account",
            "account_name",
            "target_amount",
            "target_date",
            "status",
            "accumulated",
            "remaining",
            "progress",
            "monthly_needed",
            "is_overdue",
            "account_shortfall",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def _accumulated(self, goal):
        value = getattr(goal, "accumulated", None)
        return selectors.accumulated(goal) if value is None else value

    @staticmethod
    def _quantize(value):
        return value.quantize(Decimal("0.01"))

    def _remaining(self, goal):
        return self._quantize(max(goal.target_amount - self._accumulated(goal), ZERO))

    def get_remaining(self, goal) -> str:
        return str(self._remaining(goal))

    def get_progress(self, goal) -> float:
        """Percentual atingido, limitado a 100."""
        ratio = self._accumulated(goal) / goal.target_amount * 100
        return min(round(float(ratio), 1), 100.0)

    def get_monthly_needed(self, goal) -> str | None:
        """Aporte mensal necessário para chegar ao valor na data prevista."""
        remaining = self._remaining(goal)
        if goal.status != Goal.Status.ACTIVE or not goal.target_date or not remaining:
            return None
        today = timezone.localdate()
        months = (
            (goal.target_date.year - today.year) * 12
            + (goal.target_date.month - today.month)
            + 1
        )
        if months < 1:
            return None
        return str((remaining / months).quantize(Decimal("0.01"), rounding=ROUND_UP))

    def get_account_shortfall(self, goal) -> str | None:
        """Quanto falta na conta para cobrir o que está reservado para metas.

        Acontece quando o dinheiro reservado é gasto. É um valor da conta (pode
        envolver várias metas), mostrado em cada meta afetada.
        """
        if goal.account_id is None or goal.status == Goal.Status.CANCELLED:
            return None
        cache = self.context.setdefault("_accounts", {})
        if goal.user_id not in cache:
            cache[goal.user_id] = {a.pk: a for a in accounts_for(goal.user)}
        account = cache[goal.user_id].get(goal.account_id)
        if account is None or account.available_balance >= 0:
            return None
        return str(-account.available_balance)

    def get_is_overdue(self, goal) -> bool:
        return bool(
            goal.status == Goal.Status.ACTIVE
            and goal.target_date
            and goal.target_date < timezone.localdate()
        )

    def create(self, validated_data):
        validated_data.pop("status", None)
        return services.create_goal(**validated_data)

    def update(self, instance, validated_data):
        return services.update_goal(goal=instance, **validated_data)


class GoalContributionSerializer(serializers.ModelSerializer):
    transaction = OwnedRelatedField(Transaction, required=False, allow_null=True)
    transaction_description = serializers.CharField(
        source="transaction.description", read_only=True, default=None
    )

    class Meta:
        model = GoalContribution
        fields = [
            "id",
            "amount",
            "date",
            "note",
            "transaction",
            "transaction_description",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def create(self, validated_data):
        return services.add_contribution(**validated_data)
