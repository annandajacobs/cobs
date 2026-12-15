from rest_framework import serializers

from config.fields import OwnedRelatedField
from reports.serializers import MonthField, money
from transactions.serializers import TransactionSerializer

from . import invoices, services
from .models import Account


class AccountSerializer(serializers.ModelSerializer):
    # Na escrita, é o saldo desejado: a conta é ajustada para chegar a ele.
    current_balance = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False
    )
    projected_balance = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
    )
    reserved_balance = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
    )
    available_balance = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
    )

    # Apenas cartões de crédito; nulos nas demais contas.
    used_limit = money(read_only=True, allow_null=True)
    available_limit = money(read_only=True, allow_null=True)

    class Meta:
        model = Account
        fields = [
            "id",
            "name",
            "type",
            "institution",
            "initial_balance",
            "current_balance",
            "projected_balance",
            "reserved_balance",
            "available_balance",
            "credit_limit",
            "closing_day",
            "due_day",
            "used_limit",
            "available_limit",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def create(self, validated_data):
        return services.create_account(**validated_data)

    def update(self, instance, validated_data):
        return services.update_account(account=instance, **validated_data)


class InvoiceSerializer(serializers.Serializer):
    month = MonthField()
    closing_date = serializers.DateField()
    due_date = serializers.DateField()
    total = money()
    paid_amount = money()
    remaining = money()
    charges_count = serializers.IntegerField()
    status = serializers.ChoiceField(choices=invoices.STATUSES)


class InvoiceDetailSerializer(InvoiceSerializer):
    charges = TransactionSerializer(many=True)
    payments = TransactionSerializer(many=True)


class InvoicePaymentSerializer(serializers.Serializer):
    """Conta que paga e data do pagamento; o valor é o restante da fatura."""

    account = OwnedRelatedField(Account)
    payment_date = serializers.DateTimeField()
