from rest_framework import serializers

from categories.models import Category
from reports.serializers import MonthField, money
from transactions.serializers import OwnedRelatedField

from . import selectors, services
from .models import Budget


class BudgetSerializer(serializers.ModelSerializer):
    category = OwnedRelatedField(Category, required=False, allow_null=True)
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )
    category_color = serializers.CharField(
        source="category.color", read_only=True, default=None
    )
    month = MonthField()
    spent = money(read_only=True)
    committed = money(read_only=True)
    available = money(read_only=True)
    percentage = serializers.FloatField(read_only=True)
    projected_percentage = serializers.FloatField(read_only=True)
    level = serializers.ChoiceField(choices=selectors.Level.CHOICES, read_only=True)
    projected_level = serializers.ChoiceField(
        choices=selectors.Level.CHOICES, read_only=True
    )

    class Meta:
        model = Budget
        fields = [
            "id",
            "category",
            "category_name",
            "category_color",
            "month",
            "amount",
            "spent",
            "committed",
            "available",
            "percentage",
            "projected_percentage",
            "level",
            "projected_level",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list):
            # Categoria e mês identificam o orçamento: só o limite é editável.
            fields["category"].read_only = True
            fields["month"].read_only = True
        return fields

    def create(self, validated_data):
        budget = services.create_budget(**validated_data)
        return selectors.attach_consumption([budget])[0]

    def update(self, instance, validated_data):
        budget = services.update_budget(
            budget=instance, amount=validated_data.get("amount", instance.amount)
        )
        return selectors.attach_consumption([budget])[0]


class MonthQuerySerializer(serializers.Serializer):
    month = MonthField(required=False)


class CopySerializer(serializers.Serializer):
    month = MonthField()


class CopyResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
