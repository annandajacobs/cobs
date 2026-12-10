"""Regras de escrita de contas, independentes da camada HTTP."""

from django.core.exceptions import ValidationError

from config import integrity

from .models import Account

IN_USE = "Contas com movimentações não podem ser excluídas. Desative a conta."
USED_BY_GOALS = "Esta conta guarda o dinheiro de metas. Mude a conta das metas antes."


def create_account(*, user, **data):
    account = Account(user=user, **data)
    account.full_clean()
    return integrity.save(account, validate=account.full_clean)


def update_account(*, account, **changes):
    for field, value in changes.items():
        setattr(account, field, value)
    account.full_clean()
    return integrity.save(account, validate=account.full_clean)


def delete_account(*, account):
    if account.transactions.exists() or account.received_transfers.exists():
        raise ValidationError(IN_USE)
    if account.goals.exists():
        raise ValidationError(USED_BY_GOALS)
    integrity.delete(account, in_use_message=IN_USE)
