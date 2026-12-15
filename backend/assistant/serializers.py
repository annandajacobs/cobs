from rest_framework import serializers

from categories.models import Category
from statements import common

MAX_QUESTION = 2000
MAX_HISTORY = 20


class MessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    content = serializers.CharField(max_length=20000)


class ChatSerializer(serializers.Serializer):
    """A conversa não é guardada no servidor: o cliente a envia inteira."""

    messages = MessageSerializer(many=True, allow_empty=False, max_length=MAX_HISTORY)

    def validate_messages(self, messages):
        if messages[0]["role"] != "user" or messages[-1]["role"] != "user":
            raise serializers.ValidationError(
                "A conversa deve começar e terminar com uma pergunta."
            )
        if len(messages[-1]["content"]) > MAX_QUESTION:
            raise serializers.ValidationError(
                f"A pergunta deve ter no máximo {MAX_QUESTION} caracteres."
            )
        return messages


class AnswerSerializer(serializers.Serializer):
    text = serializers.CharField()
    sources = serializers.ListField(child=serializers.CharField())


class StatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


class CategorizeLineSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=common.MAX_DESCRIPTION)
    type = serializers.ChoiceField(choices=Category.Type.choices)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class CategorizeSerializer(serializers.Serializer):
    lines = CategorizeLineSerializer(
        many=True, allow_empty=False, max_length=common.MAX_LINES
    )


class CategorySuggestionSerializer(serializers.Serializer):
    category = serializers.IntegerField(allow_null=True)
    new_category = serializers.CharField(allow_null=True)


class CategorizeResultSerializer(serializers.Serializer):
    suggestions = CategorySuggestionSerializer(many=True)


class UncategorizedSuggestionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    transaction_date = serializers.DateTimeField()
    description = serializers.CharField()
    type = serializers.ChoiceField(choices=Category.Type.choices)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    account_name = serializers.CharField()
    category = serializers.IntegerField(allow_null=True)
    new_category = serializers.CharField(allow_null=True)


class UncategorizedResultSerializer(serializers.Serializer):
    items = UncategorizedSuggestionSerializer(many=True)
    total = serializers.IntegerField(
        help_text=(
            "Quantas movimentações estão sem categoria; "
            "só as mais recentes vêm em `items`."
        )
    )
