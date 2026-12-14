from decimal import Decimal

from rest_framework import serializers

from accounts.models import Account
from categories.models import Category
from config.fields import OwnedRelatedField

from . import ofx, services

MAX_FILE_SIZE = 2 * 1024 * 1024


class PreviewRequestSerializer(serializers.Serializer):
    account = OwnedRelatedField(Account)
    file = serializers.FileField()

    def validate_file(self, file):
        if file.size > MAX_FILE_SIZE:
            raise serializers.ValidationError("O arquivo deve ter no máximo 2 MB.")
        return file


class LineSerializer(serializers.Serializer):
    external_id = serializers.CharField(max_length=160)
    date = serializers.DateField()
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01")
    )
    type = serializers.ChoiceField(choices=Category.Type.choices)
    description = serializers.CharField(max_length=ofx.MAX_DESCRIPTION)


class PreviewLineSerializer(LineSerializer):
    status = serializers.ChoiceField(choices=services.LINE_STATUSES)


class PreviewResponseSerializer(serializers.Serializer):
    lines = PreviewLineSerializer(many=True)


class ImportLineSerializer(LineSerializer):
    category = OwnedRelatedField(Category, required=False, allow_null=True)


class ImportRequestSerializer(serializers.Serializer):
    account = OwnedRelatedField(Account)
    lines = ImportLineSerializer(many=True, allow_empty=False, max_length=ofx.MAX_LINES)


class ImportResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    skipped = serializers.IntegerField()
