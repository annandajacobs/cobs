from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from . import selectors, services
from .models import RecurringTransaction
from .serializers import GenerateResultSerializer, RecurringTransactionSerializer


class RecurrenceQuerysetMixin:
    serializer_class = RecurringTransactionSerializer
    filterset_fields = ["status", "type", "frequency"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return RecurringTransaction.objects.none()
        return selectors.recurrences_for(self.request.user)

    def reload(self, rule):
        return self.get_queryset().get(pk=rule.pk)


class RecurrenceListCreateView(RecurrenceQuerysetMixin, generics.ListCreateAPIView):
    pagination_class = None

    def perform_create(self, serializer):
        serializer.instance = self.reload(serializer.save(user=self.request.user))


class RecurrenceDetailView(
    RecurrenceQuerysetMixin, generics.RetrieveUpdateDestroyAPIView
):
    def perform_update(self, serializer):
        serializer.instance = self.reload(serializer.save())

    def perform_destroy(self, instance):
        services.delete_recurrence(rule=instance)


class _RecurrenceAction(RecurrenceQuerysetMixin, generics.GenericAPIView):
    operation = None

    @extend_schema(request=None)
    def post(self, request, pk):
        rule = self.operation(rule=self.get_object())
        return Response(self.get_serializer(self.reload(rule)).data)


class RecurrencePauseView(_RecurrenceAction):
    operation = staticmethod(services.pause_recurrence)


class RecurrenceResumeView(_RecurrenceAction):
    operation = staticmethod(services.resume_recurrence)


class RecurrenceGenerateView(APIView):
    """Gera as ocorrências devidas de todas as recorrências ativas do usuário."""

    @extend_schema(request=None, responses=GenerateResultSerializer)
    def post(self, request):
        return Response(services.generate_for_user(request.user))
