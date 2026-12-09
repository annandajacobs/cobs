"""Regras de escrita de contas, independentes da camada HTTP."""

from django.core.exceptions import ValidationError

from .models import Account


def create_account(*, user, **data):
    account = Account(user=user, **data)
    account.full_clean()
    account.save()
    return account


def update_account(*, account, **changes):
    for field, value in changes.items():
        setattr(account, field, value)
    account.full_clean()
    account.save()
    return account


def delete_account(*, account):
    if account.transactions.exists() or account.received_transfers.exists():
        raise ValidationError(
            "Contas com movimentações não podem ser excluídas. Desative a conta."
        )
    account.delete()
