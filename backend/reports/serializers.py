from datetime import date

from rest_framework import serializers


def money(**kwargs):
    return serializers.DecimalField(max_digits=18, decimal_places=2, **kwargs)


class MonthField(serializers.DateField):
    """Mês no formato AAAA-MM, representado pelo primeiro dia."""

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m", input_formats=["%Y-%m"], **kwargs)

    def to_internal_value(self, value):
        month = super().to_internal_value(value)
        if not date(1900, 1, 1) <= month <= date(2200, 12, 1):
            raise serializers.ValidationError("Mês fora do intervalo permitido.")
        return month


class SummaryQuerySerializer(serializers.Serializer):
    month = MonthField(required=False)


class CategoryQuerySerializer(serializers.Serializer):
    month = MonthField(required=False)
    type = serializers.ChoiceField(choices=["income", "expense"], default="expense")


class MonthlyQuerySerializer(serializers.Serializer):
    months = serializers.IntegerField(min_value=1, max_value=24, default=6)
    until = MonthField(required=False)


class TotalsSerializer(serializers.Serializer):
    income = money()
    expense = money()
    net = money()
    refunds = money()
    pending_income = money()
    pending_expense = money()


class SummarySerializer(TotalsSerializer):
    month = MonthField()
    total_balance = money()
    projected_balance = money()
    reserved_for_goals = money()
    available_balance = money()
    previous = TotalsSerializer()


class CategoryTotalSerializer(serializers.Serializer):
    category_id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    color = serializers.CharField()
    total = money()
    percentage = serializers.FloatField()


class ByCategorySerializer(serializers.Serializer):
    month = MonthField()
    type = serializers.CharField()
    total = money()
    categories = CategoryTotalSerializer(many=True)


class MonthlySerializer(serializers.Serializer):
    month = MonthField()
    income = money()
    expense = money()
    net = money()
