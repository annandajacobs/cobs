"""Consultas de leitura de contas. Sempre limitadas ao usuário informado."""

from decimal import Decimal

from django.db.models import DecimalField, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from transactions.models import Transaction

from .models import Account

MONEY = DecimalField(max_digits=16, decimal_places=2)


def _total(account_field, **filters):
    """Soma das movimentações ligadas à conta externa por `account_field`."""
    totals = (
        Transaction.objects.filter(**{account_field: OuterRef("pk")}, **filters)
        .order_by()
        .values(account_field)
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return Coalesce(Subquery(totals), Value(Decimal("0")), output_field=MONEY)


def _balance(**filters):
    return (
        F("initial_balance")
        + _total("account", type=Transaction.Type.INCOME, **filters)
        - _total("account", type=Transaction.Type.EXPENSE, **filters)
        - _total("account", type=Transaction.Type.TRANSFER, **filters)
        + _total("destination_account", type=Transaction.Type.TRANSFER, **filters)
    )


def accounts_for(user):
    """Contas do usuário com saldo atual (realizado) e previsto (com pendentes)."""
    return Account.objects.filter(user=user).annotate(
        current_balance=_balance(status=Transaction.Status.PAID),
        projected_balance=_balance(),
    )
