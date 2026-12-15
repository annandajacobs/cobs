from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response

from . import selectors, services
from .filters import TransactionFilter
from .models import Transaction
from .serializers import (
    BulkCategorizeResultSerializer,
    BulkCategorizeSerializer,
    BulkDeleteResultSerializer,
    BulkDeleteSerializer,
    RefundSerializer,
    TransactionSerializer,
)


class TransactionQuerysetMixin:
    serializer_class = TransactionSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return Transaction.objects.none()
        return selectors.transactions_for(self.request.user)


class TransactionListCreateView(TransactionQuerysetMixin, generics.ListCreateAPIView):
    filterset_class = TransactionFilter

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TransactionDetailView(
    TransactionQuerysetMixin, generics.RetrieveUpdateDestroyAPIView
):
    def perform_destroy(self, instance):
        services.delete_transaction(transaction=instance)


class TransactionRefundView(TransactionQuerysetMixin, generics.GenericAPIView):
    """Registra o estorno (total ou parcial) de uma despesa realizada."""

    @extend_schema(request=RefundSerializer, responses={201: TransactionSerializer})
    def post(self, request, pk):
        original = self.get_object()
        data = RefundSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        refund = services.refund_transaction(original=original, **data.validated_data)
        refund = self.get_queryset().get(pk=refund.pk)
        return Response(
            self.get_serializer(refund).data, status=status.HTTP_201_CREATED
        )


class TransactionBulkDeleteView(generics.GenericAPIView):
    """Exclui várias movimentações; as que não puderem sair vêm com o motivo."""

    serializer_class = BulkDeleteSerializer

    @extend_schema(request=BulkDeleteSerializer, responses=BulkDeleteResultSerializer)
    def post(self, request):
        data = BulkDeleteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        result = services.delete_transactions(
            user=request.user, ids=data.validated_data["ids"]
        )
        return Response(BulkDeleteResultSerializer(result).data)


class TransactionBulkCategorizeView(generics.GenericAPIView):
    """Dá categoria a várias movimentações sem categoria."""

    serializer_class = BulkCategorizeSerializer

    @extend_schema(
        request=BulkCategorizeSerializer, responses=BulkCategorizeResultSerializer
    )
    def post(self, request):
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        result = services.categorize_transactions(
            user=request.user, items=data.validated_data["items"]
        )
        return Response(BulkCategorizeResultSerializer(result).data)
