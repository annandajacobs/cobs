"""Consultas de leitura de contas. Sempre limitadas ao usuário informado."""

from decimal import Decimal

from django.db.models import (
    Case,
    DecimalField,
    F,
    OuterRef,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Greatest

from goals.models import Goal, GoalContribution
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
        + _total("account", type=Transaction.Type.REFUND, **filters)
        - _total("account", type=Transaction.Type.EXPENSE, **filters)
        - _total("account", type=Transaction.Type.TRANSFER, **filters)
        + _total("destination_account", type=Transaction.Type.TRANSFER, **filters)
    )


def _reserved():
    """Quanto do saldo da conta está reservado para metas não canceladas."""
    totals = (
        GoalContribution.objects.filter(goal__account=OuterRef("pk"))
        .exclude(goal__status=Goal.Status.CANCELLED)
        .order_by()
        .values("goal__account")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return Coalesce(Subquery(totals), Value(Decimal("0")), output_field=MONEY)


def accounts_for(user):
    """Contas do usuário com saldo atual (realizado) e previsto (com pendentes).

    Movimentações canceladas não entram em nenhum dos dois. O saldo livre é o
    atual menos o reservado para metas (negativo se o dinheiro reservado já
    foi gasto). Em cartões, `projected_balance` é a dívida (negativa).
    """
    return Account.objects.filter(user=user).annotate(
        current_balance=_balance(status=Transaction.Status.PAID),
        projected_balance=_balance(status__in=Transaction.EFFECTIVE_STATUSES),
        reserved_balance=_reserved(),
        available_balance=F("current_balance") - F("reserved_balance"),
        # Cartões: o limite fica comprometido pelo total das compras (inclusive
        # parcelas futuras) até a fatura ser paga. Nulo nas demais contas.
        available_limit=F("credit_limit") + F("projected_balance"),
        used_limit=Case(
            When(
                type=Account.Type.CREDIT_CARD,
                then=Greatest(
                    F("credit_limit") - F("available_limit"),
                    Value(Decimal("0"), output_field=MONEY),
                ),
            ),
            default=None,
            output_field=MONEY,
        ),
    )
