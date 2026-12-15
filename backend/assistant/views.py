from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from transactions import selectors, services

from . import agent, categorize
from .serializers import (
    AnswerSerializer,
    CategorizeResultSerializer,
    CategorizeSerializer,
    ChatSerializer,
    StatusSerializer,
    UncategorizedResultSerializer,
)


class StatusView(APIView):
    @extend_schema(responses=StatusSerializer)
    def get(self, request):
        return Response({"enabled": settings.ASSISTANT_ENABLED})


class ChatView(APIView):
    # Cada pergunta é paga: o limite protege contra uso descontrolado.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(request=ChatSerializer, responses=AnswerSerializer)
    def post(self, request):
        if not settings.ASSISTANT_ENABLED:
            return Response({"detail": agent.NOT_CONFIGURED}, status=503)
        serializer = ChatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reply = agent.answer(request.user, serializer.validated_data["messages"])
        except agent.AssistantError as error:
            return Response({"detail": str(error)}, status=error.status)
        return Response(AnswerSerializer(reply).data)


class CategorizeView(APIView):
    """Sugere categorias para lançamentos de um extrato, sem gravar nada."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(request=CategorizeSerializer, responses=CategorizeResultSerializer)
    def post(self, request):
        if not settings.ASSISTANT_ENABLED:
            return Response({"detail": agent.NOT_CONFIGURED}, status=503)
        serializer = CategorizeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            suggestions = categorize.suggest(
                request.user, serializer.validated_data["lines"]
            )
        except agent.AssistantError as error:
            return Response({"detail": str(error)}, status=error.status)
        return Response({"suggestions": suggestions})


class CategorizeTransactionsView(APIView):
    """Sugere categorias para as movimentações sem categoria, sem gravar nada.

    A aplicação fica a cargo de `POST /api/transactions/bulk-categorize/`,
    depois que o usuário revisa as sugestões.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(request=None, responses=UncategorizedResultSerializer)
    def post(self, request):
        if not settings.ASSISTANT_ENABLED:
            return Response({"detail": agent.NOT_CONFIGURED}, status=503)
        pending = selectors.uncategorized(request.user)
        total = pending.count()
        items = list(pending[: services.MAX_BULK_CATEGORIZE])
        if not items:
            return Response({"items": [], "total": 0})
        lines = [
            {"description": t.description, "type": t.type, "amount": t.amount}
            for t in items
        ]
        try:
            suggestions = categorize.suggest(request.user, lines)
        except agent.AssistantError as error:
            return Response({"detail": str(error)}, status=error.status)
        result = [
            {
                "id": t.pk,
                "transaction_date": t.transaction_date,
                "description": t.description,
                "type": t.type,
                "amount": t.amount,
                "account_name": t.account.name,
                **suggestion,
            }
            for t, suggestion in zip(items, suggestions, strict=True)
        ]
        return Response(
            UncategorizedResultSerializer({"items": result, "total": total}).data
        )
