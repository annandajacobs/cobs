from decimal import Decimal

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.models import Account
from categories.models import Category

from . import services
from .models import Transaction


@extend_schema_field(OpenApiTypes.INT)
class OwnedRelatedField(serializers.PrimaryKeyRelatedField):
    """Só aceita registros do usuário autenticado.

    Ids de outros usuários são tratados como inexistentes, sem revelar nada.
    """

    def __init__(self, model, **kwargs):
        self.model = model
        super().__init__(**kwargs)

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return self.model.objects.none()
        return self.model.objects.filter(user=request.user)


class TransactionSerializer(serializers.ModelSerializer):
    account = OwnedRelatedField(Account)
    destination_account = OwnedRelatedField(Account, required=False, allow_null=True)
    category = OwnedRelatedField(Category, required=False, allow_null=True)
    account_name = serializers.CharField(source="account.name", read_only=True)
    destination_account_name = serializers.CharField(
        source="destination_account.name", read_only=True, default=None
    )
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )
    installment_count = serializers.IntegerField(
        source="installment_purchase.installment_count", read_only=True, default=None
    )
    refund_of_description = serializers.CharField(
        source="refund_of.description", read_only=True, default=None
    )
    refunded_amount = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True, default=None
    )

    class Meta:
        model = Transaction
        fields = [
            "id",
            "account",
            "account_name",
            "destination_account",
            "destination_account_name",
            "category",
            "category_name",
            "type",
            "description",
            "amount",
            "transaction_date",
            "status",
            "recurrence",
            "occurrence_date",
            "installment_purchase",
            "installment_number",
            "installment_count",
            "refund_of",
            "refund_of_description",
            "refunded_amount",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "recurrence",
            "occurrence_date",
            "installment_purchase",
            "installment_number",
            "refund_of",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        return services.create_transaction(**validated_data)

    def update(self, instance, validated_data):
        return services.update_transaction(transaction=instance, **validated_data)


class RefundSerializer(serializers.Serializer):
    """Devolução de uma despesa; a conta padrão é a da compra."""

    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01")
    )
    transaction_date = serializers.DateTimeField()
    status = serializers.ChoiceField(
        choices=[Transaction.Status.PAID, Transaction.Status.PENDING],
        default=Transaction.Status.PAID,
    )
    account = OwnedRelatedField(Account, required=False, allow_null=True)
    description = serializers.CharField(max_length=200, required=False, default="")
