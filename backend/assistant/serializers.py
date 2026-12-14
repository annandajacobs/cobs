from rest_framework import serializers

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
