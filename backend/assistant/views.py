from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import agent
from .serializers import AnswerSerializer, ChatSerializer, StatusSerializer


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
