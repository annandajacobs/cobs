"""Regras de escrita de contas, independentes da camada HTTP."""

from django.core.exceptions import ValidationError
from django.db import transaction as db

from config import integrity

from .models import Account
from .selectors import accounts_for

IN_USE = "Contas com movimentações não podem ser excluídas. Desative a conta."
USED_BY_GOALS = "Esta conta guarda o dinheiro de metas. Mude a conta das metas antes."


BOTH_BALANCES = "Informe o saldo inicial ou o saldo atual, não os dois."
CARD_BALANCE = (
    "Cartões não têm saldo para ajustar: o valor vem das compras e dos pagamentos."
)


def create_account(*, user, current_balance=None, **data):
    if current_balance is not None:
        if "initial_balance" in data:
            raise ValidationError({"current_balance": BOTH_BALANCES})
        # Sem movimentações ainda, o saldo atual é o inicial.
        data["initial_balance"] = current_balance
    account = Account(user=user, **data)
    if current_balance is not None and account.is_card:
        raise ValidationError({"current_balance": CARD_BALANCE})
    account.full_clean()
    return integrity.save(account, validate=account.full_clean)


CARD_TYPE_LOCKED = (
    "Uma conta com movimentações não pode virar cartão de crédito nem deixar de ser."
)


def update_account(*, account, current_balance=None, **changes):
    """Altera a conta; `current_balance` ajusta o saldo para o valor informado.

    O ajuste muda o saldo inicial (saldo atual desejado menos o efeito das
    movimentações realizadas), sem criar movimentação: relatórios, orçamentos
    e o histórico de receitas e despesas continuam iguais.
    """
    if current_balance is None:
        return _update(account, changes)
    if "initial_balance" in changes:
        raise ValidationError({"current_balance": BOTH_BALANCES})
    with db.atomic():
        # Bloqueia a conta: um lançamento simultâneo não desfaz o ajuste.
        Account.objects.select_for_update().filter(pk=account.pk).first()
        fresh = accounts_for(account.user).get(pk=account.pk)
        if fresh.is_card or changes.get("type") == Account.Type.CREDIT_CARD:
            raise ValidationError({"current_balance": CARD_BALANCE})
        changes["initial_balance"] = fresh.initial_balance + (
            current_balance - fresh.current_balance
        )
        return _update(account, changes)


def _update(account, changes):
    was_card = account.is_card
    for field, value in changes.items():
        setattr(account, field, value)
    if account.is_card != was_card and (
        account.transactions.exists() or account.received_transfers.exists()
    ):
        raise ValidationError({"type": CARD_TYPE_LOCKED})
    account.full_clean()
    return integrity.save(account, validate=account.full_clean)


def delete_account(*, account):
    if account.transactions.exists() or account.received_transfers.exists():
        raise ValidationError(IN_USE)
    if account.goals.exists():
        raise ValidationError(USED_BY_GOALS)
    integrity.delete(account, in_use_message=IN_USE)
