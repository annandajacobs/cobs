"""Regras de escrita de movimentações, independentes da camada HTTP.

É o ponto único de entrada para criar ou alterar movimentações (API,
recorrências, parcelamentos e, no futuro, ferramentas de um agente). O saldo
das contas é sempre calculado a partir das movimentações, então nada além do
próprio registro precisa mudar.

Estornos são movimentações próprias (tipo `refund`) ligadas à despesa original.
Entram na data em que o dinheiro volta, podem ser parciais e nunca alteram a
despesa original, de modo que relatórios de meses anteriores não mudam.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.db.models import Sum

from config import integrity

from .models import Transaction

Status = Transaction.Status
Type = Transaction.Type

_INACTIVE_MESSAGES = {
    "account": "Não é possível utilizar uma conta inativa.",
    "destination_account": "A conta de destino está inativa.",
    "category": "Não é possível utilizar uma categoria inativa.",
}

# Mudanças de situação permitidas: cancelar vale para o que ainda não
# aconteceu; uma despesa realizada é desfeita com um estorno.
_TRANSITIONS = {
    Status.PENDING: {Status.PAID, Status.CANCELLED},
    Status.PAID: {Status.PENDING},
    Status.CANCELLED: {Status.PENDING},
}

CANCEL_PAID = (
    "Apenas movimentações pendentes podem ser canceladas. "
    "Para desfazer uma despesa realizada, registre um estorno."
)
INSTALLMENT_LOCKED = (
    "O valor e o tipo de uma parcela são definidos pela compra parcelada."
)
INSTALLMENT_DELETE = (
    "Parcelas não podem ser excluídas individualmente. "
    "Cancele a parcela ou exclua a compra parcelada."
)
REFUND_LOCKED = "O tipo, a categoria e a despesa de origem de um estorno não mudam."
HAS_REFUNDS = "Esta despesa possui estornos. Exclua ou cancele os estornos antes."
REFUND_EXCEEDS = "O total estornado não pode ultrapassar o valor da despesa."
NOT_REFUNDABLE = "Apenas despesas realizadas podem ser estornadas."


def refunded_total(original, exclude=None):
    """Soma dos estornos que movimentam dinheiro (realizados ou pendentes)."""
    refunds = original.refunds.filter(status__in=Transaction.EFFECTIVE_STATUSES)
    if exclude is not None:
        refunds = refunds.exclude(pk=exclude.pk)
    return refunds.aggregate(total=Sum("amount", default=Decimal("0")))["total"]


def ensure_active(instance, fields=None):
    """Recusa contas e categorias inativas nos campos informados (todos, se None).

    Vale para movimentações e para o que as gera (regras de recorrência).
    """
    errors = {
        field: message
        for field, message in _INACTIVE_MESSAGES.items()
        if (fields is None or field in fields)
        and getattr(instance, field) is not None
        and not getattr(instance, field).is_active
    }
    if errors:
        raise ValidationError(errors)


def _validate_and_save(transaction, newly_assigned):
    # As CheckConstraints repetem clean(); o banco continua a aplicá-las.
    def validate():
        transaction.full_clean(validate_constraints=False)

    validate()

    # Registros inativos não recebem novos vínculos, mas movimentações antigas
    # continuam editáveis.
    ensure_active(transaction, newly_assigned)

    return integrity.save(transaction, validate=validate)


def create_transaction(*, user, **data):
    transaction = Transaction(user=user, **data)
    if transaction.type == Type.REFUND:
        raise ValidationError(
            {"type": "Estornos são registrados a partir da despesa original."}
        )
    if transaction.status not in Transaction.EFFECTIVE_STATUSES:
        raise ValidationError(
            {"status": "Novas movimentações devem ser realizadas ou pendentes."}
        )
    return _validate_and_save(transaction, set(_INACTIVE_MESSAGES))


def _lock(original):
    return Transaction.objects.select_for_update(of=("self",)).get(pk=original.pk)


def refund_transaction(
    *,
    original,
    amount,
    transaction_date,
    status=Status.PAID,
    account=None,
    description="",
):
    """Registra a devolução (total ou parcial) de uma despesa realizada."""
    with db.atomic():
        # O bloqueio impede que estornos simultâneos ultrapassem o valor.
        original = _lock(original)
        if original.type != Type.EXPENSE or original.status != Status.PAID:
            raise ValidationError(NOT_REFUNDABLE)
        if status not in Transaction.EFFECTIVE_STATUSES:
            raise ValidationError(
                {"status": "O estorno deve ser realizado ou pendente."}
            )
        if refunded_total(original) + amount > original.amount:
            raise ValidationError({"amount": REFUND_EXCEEDS})
        refund = Transaction(
            user=original.user,
            type=Type.REFUND,
            refund_of=original,
            account=account or original.account,
            category=original.category,
            amount=amount,
            transaction_date=transaction_date,
            status=status,
            description=description or f"Estorno: {original.description}"[:200],
        )
        # A categoria vem da compra: pode estar inativa sem impedir o estorno.
        return _validate_and_save(refund, {"account"})


def update_transaction(*, transaction, **changes):
    def changed(field):
        return field in changes and changes[field] != getattr(transaction, field)

    new_status = changes.get("status", transaction.status)
    if (
        new_status != transaction.status
        and new_status not in _TRANSITIONS[transaction.status]
    ):
        message = (
            CANCEL_PAID
            if new_status == Status.CANCELLED
            else "Esta mudança de situação não é permitida."
        )
        raise ValidationError({"status": message})

    if transaction.installment_purchase_id and (changed("amount") or changed("type")):
        raise ValidationError(INSTALLMENT_LOCKED)

    with db.atomic():
        if transaction.type == Type.REFUND:
            if changed("type") or changed("category") or changed("refund_of"):
                raise ValidationError(REFUND_LOCKED)
            original = _lock(transaction.refund_of)
            amount = changes.get("amount", transaction.amount)
            others = refunded_total(original, exclude=transaction)
            if (
                new_status in Transaction.EFFECTIVE_STATUSES
                and others + amount > original.amount
            ):
                raise ValidationError({"amount": REFUND_EXCEEDS})
        elif transaction.type == Type.EXPENSE and transaction.refunds.exists():
            # A despesa devolvida continua realizada e cobrindo os estornos.
            refunded = refunded_total(_lock(transaction))
            if changed("type") or new_status != Status.PAID:
                raise ValidationError(HAS_REFUNDS)
            if changes.get("amount", transaction.amount) < refunded:
                raise ValidationError({"amount": REFUND_EXCEEDS})

        newly_assigned = set()
        for field, value in changes.items():
            if field in _INACTIVE_MESSAGES and getattr(transaction, field) != value:
                newly_assigned.add(field)
            setattr(transaction, field, value)
        return _validate_and_save(transaction, newly_assigned)


def delete_transaction(*, transaction):
    if transaction.installment_purchase_id:
        raise ValidationError(INSTALLMENT_DELETE)
    if transaction.refunds.exists():
        raise ValidationError(HAS_REFUNDS)
    integrity.delete(transaction, in_use_message=HAS_REFUNDS)
