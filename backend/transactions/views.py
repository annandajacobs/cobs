from rest_framework import generics

from . import selectors, services
from .filters import TransactionFilter
from .models import Transaction
from .serializers import TransactionSerializer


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
