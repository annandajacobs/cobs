from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.response import Response

from . import selectors, services
from .models import InstallmentPurchase
from .serializers import (
    CancelResultSerializer,
    InstallmentPurchaseDetailSerializer,
    InstallmentPurchaseSerializer,
)


class PurchaseQuerysetMixin:
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return InstallmentPurchase.objects.none()
        return selectors.purchases_for(self.request.user)


class PurchaseListCreateView(PurchaseQuerysetMixin, generics.ListCreateAPIView):
    serializer_class = InstallmentPurchaseSerializer

    def perform_create(self, serializer):
        purchase = serializer.save(user=self.request.user)
        serializer.instance = self.get_queryset().get(pk=purchase.pk)


class PurchaseDetailView(PurchaseQuerysetMixin, generics.RetrieveDestroyAPIView):
    """Compra com todas as parcelas. Parcelas são alteradas em /transactions/."""

    serializer_class = InstallmentPurchaseDetailSerializer

    def perform_destroy(self, instance):
        services.delete_purchase(purchase=instance)


class PurchaseCancelView(PurchaseQuerysetMixin, generics.GenericAPIView):
    serializer_class = CancelResultSerializer

    @extend_schema(request=None, responses=CancelResultSerializer)
    def post(self, request, pk):
        cancelled = services.cancel_purchase(purchase=self.get_object())
        return Response({"cancelled": cancelled})
