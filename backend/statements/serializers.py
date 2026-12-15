from decimal import Decimal

from rest_framework import serializers

from accounts.models import Account
from categories.models import Category
from config.fields import OwnedRelatedField
from reports.serializers import MonthField
from transactions.models import Transaction

from . import common, services

MAX_FILE_SIZE = 2 * 1024 * 1024


class PreviewRequestSerializer(serializers.Serializer):
    account = OwnedRelatedField(Account)
    file = serializers.FileField()
    invert = serializers.BooleanField(default=False)
    invoice_month = MonthField(required=False)
    # Só para CSV cujas colunas não foram reconhecidas.
    date_column = serializers.CharField(required=False, max_length=100)
    amount_column = serializers.CharField(required=False, max_length=100)
    description_column = serializers.CharField(required=False, max_length=100)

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
    description = serializers.CharField(max_length=common.MAX_DESCRIPTION)


class MatchSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    description = serializers.CharField()
    date = serializers.DateField()
    status = serializers.ChoiceField(choices=Transaction.Status.choices)


class InvoiceSuggestionSerializer(serializers.Serializer):
    card = serializers.IntegerField()
    card_name = serializers.CharField()
    month = MonthField()


class RefundCandidateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    description = serializers.CharField()
    date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class PreviewLineSerializer(LineSerializer):
    status = serializers.ChoiceField(choices=services.LINE_STATUSES)
    suggested_action = serializers.ChoiceField(
        choices=services.ACTIONS, allow_null=True
    )
    refunds = RefundCandidateSerializer(many=True)
    match = MatchSerializer(allow_null=True)
    invoice = InvoiceSuggestionSerializer(allow_null=True)
    suggested_category = serializers.IntegerField(allow_null=True)
    suggested_account = serializers.IntegerField(allow_null=True)


class PreviewResponseSerializer(serializers.Serializer):
    lines = PreviewLineSerializer(many=True)


class ImportLineSerializer(LineSerializer):
    """Uma linha e o que fazer com ela; os demais campos dependem da ação."""

    action = serializers.ChoiceField(choices=services.ACTIONS, default=services.CREATE)
    category = OwnedRelatedField(Category, required=False, allow_null=True)
    # Nome de uma categoria a criar com a importação, no lugar de `category`.
    new_category = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=Category._meta.get_field("name").max_length,
    )
    transaction = OwnedRelatedField(Transaction, required=False, allow_null=True)
    counterpart = OwnedRelatedField(Account, required=False, allow_null=True)
    card = OwnedRelatedField(Account, required=False, allow_null=True)
    month = MonthField(required=False, allow_null=True)

    def validate(self, data):
        if data.get("new_category") and data.get("category"):
            raise serializers.ValidationError(
                "Escolha uma categoria existente ou uma nova, não as duas."
            )
        return data


class ImportRequestSerializer(serializers.Serializer):
    account = OwnedRelatedField(Account)
    invoice_month = MonthField(required=False, allow_null=True)
    lines = ImportLineSerializer(
        many=True, allow_empty=False, max_length=common.MAX_LINES
    )


class ImportResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    matched = serializers.IntegerField()
    skipped = serializers.IntegerField()
