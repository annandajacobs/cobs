from rest_framework import serializers

from accounts.models import Account
from categories.models import Category
from config import schedule
from config.fields import OwnedRelatedField
from reports.serializers import money
from transactions.serializers import TransactionSerializer

from . import selectors, services
from .models import InstallmentPurchase


class InstallmentPurchaseSerializer(serializers.ModelSerializer):
    account = OwnedRelatedField(Account)
    category = OwnedRelatedField(Category, required=False, allow_null=True)
    account_name = serializers.CharField(source="account.name", read_only=True)
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )
    installment_amount = serializers.SerializerMethodField()
    paid_count = serializers.IntegerField(read_only=True)
    pending_count = serializers.IntegerField(read_only=True)
    cancelled_count = serializers.IntegerField(read_only=True)
    paid_amount = money(read_only=True)
    pending_amount = money(read_only=True)
    next_due_date = serializers.DateTimeField(read_only=True, allow_null=True)

    class Meta:
        model = InstallmentPurchase
        fields = [
            "id",
            "account",
            "account_name",
            "category",
            "category_name",
            "description",
            "total_amount",
            "installment_count",
            "installment_amount",
            "first_due_date",
            "paid_count",
            "pending_count",
            "cancelled_count",
            "paid_amount",
            "pending_amount",
            "next_due_date",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_installment_amount(self, purchase) -> str:
        """Valor das parcelas; a primeira pode ter centavos a mais."""
        amounts = schedule.split_amount(
            purchase.total_amount, purchase.installment_count
        )
        return str(amounts[-1])

    def create(self, validated_data):
        return services.create_purchase(**validated_data)


class InstallmentPurchaseDetailSerializer(InstallmentPurchaseSerializer):
    installments = serializers.SerializerMethodField()

    class Meta(InstallmentPurchaseSerializer.Meta):
        fields = [*InstallmentPurchaseSerializer.Meta.fields, "installments"]

    def get_installments(self, purchase) -> list[dict]:
        return TransactionSerializer(
            selectors.installments_of(purchase), many=True, context=self.context
        ).data


class CancelResultSerializer(serializers.Serializer):
    cancelled = serializers.IntegerField()
