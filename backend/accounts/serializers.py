from rest_framework import serializers

from . import services
from .models import Account


class AccountSerializer(serializers.ModelSerializer):
    current_balance = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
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
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def create(self, validated_data):
        return services.create_account(**validated_data)

    def update(self, instance, validated_data):
        return services.update_account(account=instance, **validated_data)
