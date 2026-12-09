from rest_framework import generics

from . import selectors, services
from .models import Account
from .serializers import AccountSerializer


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
