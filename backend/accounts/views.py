from django.core.exceptions import ValidationError
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from transactions.serializers import TransactionSerializer

from . import invoices, selectors, services
from .models import Account
from .serializers import (
    AccountSerializer,
    InvoiceDetailSerializer,
    InvoicePaymentSerializer,
    InvoiceSerializer,
)


class AccountQuerysetMixin:
    serializer_class = AccountSerializer
    filterset_fields = ["is_active", "type"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return Account.objects.none()
        return selectors.accounts_for(self.request.user).order_by("name")


class AccountListCreateView(AccountQuerysetMixin, generics.ListCreateAPIView):
    pagination_class = None

    def perform_create(self, serializer):
        account = serializer.save(user=self.request.user)
        # Recarrega para incluir os saldos calculados na resposta.
        serializer.instance = self.get_queryset().get(pk=account.pk)


class AccountDetailView(AccountQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        account = serializer.save()
        serializer.instance = self.get_queryset().get(pk=account.pk)

    def perform_destroy(self, instance):
        services.delete_account(account=instance)


class CardMixin:
    """Cartão do usuário autenticado; outras contas e contas alheias dão 404."""

    def get_card(self, request, pk):
        card = generics.get_object_or_404(selectors.accounts_for(request.user), pk=pk)
        if not card.is_card:
            raise ValidationError(invoices.NOT_A_CARD)
        return card


class InvoiceListView(CardMixin, APIView):
    @extend_schema(responses=InvoiceSerializer(many=True))
    def get(self, request, pk):
        card = self.get_card(request, pk)
        return Response(InvoiceSerializer(invoices.invoices_of(card), many=True).data)


class InvoiceDetailView(CardMixin, APIView):
    @extend_schema(responses=InvoiceDetailSerializer)
    def get(self, request, pk, month):
        card = self.get_card(request, pk)
        month = invoices.parse_month(month)
        data = {
            **invoices.invoice_of(card, month),
            "charges": invoices.charges_of(card, month),
            "payments": invoices.payments_of(card, month),
        }
        return Response(
            InvoiceDetailSerializer(data, context={"request": request}).data
        )


class InvoicePayView(CardMixin, APIView):
    @extend_schema(
        request=InvoicePaymentSerializer, responses={201: TransactionSerializer}
    )
    def post(self, request, pk, month):
        card = self.get_card(request, pk)
        month = invoices.parse_month(month)
        serializer = InvoicePaymentSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        payment = invoices.pay_invoice(
            card=card,
            month=month,
            from_account=serializer.validated_data["account"],
            payment_date=serializer.validated_data["payment_date"],
        )
        return Response(
            TransactionSerializer(payment, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
