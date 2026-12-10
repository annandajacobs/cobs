from rest_framework import serializers

from accounts.models import Account
from categories.models import Category
from transactions.serializers import OwnedRelatedField

from . import services
from .models import RecurringTransaction


class RecurringTransactionSerializer(serializers.ModelSerializer):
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
    occurrence_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = RecurringTransaction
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
            "frequency",
            "start_date",
            "end_date",
            "next_occurrence",
            "status",
            "occurrence_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "next_occurrence",
            "status",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list):
            fields["frequency"].read_only = True
            fields["start_date"].read_only = True
        return fields

    def create(self, validated_data):
        return services.create_recurrence(**validated_data)

    def update(self, instance, validated_data):
        return services.update_recurrence(rule=instance, **validated_data)


class GenerateResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    failed = serializers.ListField(child=serializers.DictField())
