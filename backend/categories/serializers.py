from rest_framework import serializers

from . import services
from .models import Category


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "type", "color", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def create(self, validated_data):
        return services.create_category(**validated_data)

    def update(self, instance, validated_data):
        return services.update_category(category=instance, **validated_data)
