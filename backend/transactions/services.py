"""Regras de escrita de movimentações, independentes da camada HTTP.

É o ponto único de entrada para criar ou alterar movimentações (API hoje,
ferramentas de um agente no futuro). O saldo das contas é sempre calculado a
partir das movimentações, então nada além do próprio registro precisa mudar.
"""

from django.core.exceptions import ValidationError

from config import integrity

from .models import Transaction

_INACTIVE_MESSAGES = {
    "account": "Não é possível utilizar uma conta inativa.",
    "destination_account": "A conta de destino está inativa.",
    "category": "Não é possível utilizar uma categoria inativa.",
}


def _validate_and_save(transaction, newly_assigned):
    # As CheckConstraints repetem clean(); o banco continua a aplicá-las.
    def validate():
        transaction.full_clean(validate_constraints=False)

    validate()

    # Registros inativos não recebem novos vínculos, mas movimentações antigas
    # continuam editáveis.
    errors = {
        field: message
        for field, message in _INACTIVE_MESSAGES.items()
        if field in newly_assigned
        and getattr(transaction, field) is not None
        and not getattr(transaction, field).is_active
    }
    if errors:
        raise ValidationError(errors)

    return integrity.save(transaction, validate=validate)


def create_transaction(*, user, **data):
    transaction = Transaction(user=user, **data)
    return _validate_and_save(transaction, set(_INACTIVE_MESSAGES))


def update_transaction(*, transaction, **changes):
    newly_assigned = set()
    for field, value in changes.items():
        if field in _INACTIVE_MESSAGES and getattr(transaction, field) != value:
            newly_assigned.add(field)
        setattr(transaction, field, value)
    return _validate_and_save(transaction, newly_assigned)


def delete_transaction(*, transaction):
    transaction.delete()
