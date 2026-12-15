from decimal import Decimal

from rest_framework import serializers

from accounts.models import Account
from categories.models import Category
from config.fields import OwnedRelatedField

from . import services
from .models import Transaction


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
            "invoice_month",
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
            "invoice_month",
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


class BulkDeleteSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=services.MAX_BULK_DELETE,
    )


class BulkDeleteFailureSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    description = serializers.CharField()
    reason = serializers.CharField()


class BulkDeleteResultSerializer(serializers.Serializer):
    deleted = serializers.IntegerField()
    failed = BulkDeleteFailureSerializer(many=True)
    not_found = serializers.IntegerField()


class CategorizeItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(min_value=1)
    category = OwnedRelatedField(Category, required=False, allow_null=True)
    new_category = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=Category._meta.get_field("name").max_length,
    )

    def validate(self, data):
        if bool(data.get("category")) == bool(data.get("new_category")):
            raise serializers.ValidationError(
                "Informe uma categoria existente ou o nome de uma nova."
            )
        return data


class BulkCategorizeSerializer(serializers.Serializer):
    items = CategorizeItemSerializer(
        many=True, allow_empty=False, max_length=services.MAX_BULK_CATEGORIZE
    )

    def validate_items(self, items):
        if len({item["id"] for item in items}) != len(items):
            raise serializers.ValidationError(
                "Cada movimentação deve aparecer uma vez."
            )
        return items


class BulkCategorizeResultSerializer(serializers.Serializer):
    updated = serializers.IntegerField()
    failed = BulkDeleteFailureSerializer(many=True)
    not_found = serializers.IntegerField()
