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
from django.db import connection
from django.db import transaction as db
from django.db.models import Sum
from django.utils import timezone

from accounts.models import Account
from accounts.selectors import accounts_for
from categories import services as categories
from config import integrity, schedule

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
PAYMENT_LOCKED = (
    "O pagamento de uma fatura não muda de tipo nem de cartão. "
    "Exclua o pagamento e registre outro."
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


def _assign_invoice(transaction):
    """Define a fatura de uma compra ou estorno no cartão a partir da data.

    Não sobrescreve uma fatura já definida (parcelas e pagamentos a informam).
    """
    if transaction.invoice_month is not None or not transaction.account_id:
        return
    account = transaction.account
    if account.is_card and transaction.type in (Type.EXPENSE, Type.REFUND):
        day = timezone.localtime(transaction.transaction_date).date()
        transaction.invoice_month = schedule.invoice_month(day, account.closing_day)


def _limit_usage(transaction):
    """(cartão, valor) que a movimentação consome do limite; ou (None, 0)."""
    if (
        transaction.account_id
        and transaction.type == Type.EXPENSE
        and transaction.status in Transaction.EFFECTIVE_STATUSES
        and transaction.account.is_card
    ):
        return transaction.account_id, transaction.amount
    return None, Decimal("0")


def ensure_limit(account, amount, field="amount"):
    """Bloqueia o cartão e confere se `amount` cabe no limite disponível.

    A compra consome o limite inteiro (parcelas futuras incluídas) até a fatura
    ser paga. Deve ser chamada dentro de uma transação, para que compras
    simultâneas não usem o mesmo limite duas vezes.
    """
    Account.objects.select_for_update().filter(pk=account.pk).first()
    available = accounts_for(account.user).get(pk=account.pk).available_limit
    if amount > available:
        shown = f"{max(available, 0):.2f}".replace(".", ",")
        raise ValidationError(
            {field: f"Limite insuficiente em {account.name}: disponível R$ {shown}."}
        )


def _validate_and_save(transaction, newly_assigned, previous_usage=None):
    """`previous_usage`: (cartão, valor) antes da edição; None não confere limite."""

    # As CheckConstraints repetem clean(); o banco continua a aplicá-las.
    def validate():
        transaction.full_clean(validate_constraints=False)

    _assign_invoice(transaction)
    validate()

    # Registros inativos não recebem novos vínculos, mas movimentações antigas
    # continuam editáveis.
    ensure_active(transaction, newly_assigned)

    # Só o aumento do uso do limite é conferido: reduzir ou manter nunca trava
    # (inclusive com o limite do cartão reduzido depois).
    card, usage = _limit_usage(transaction)
    previous_card, previous = previous_usage or (None, Decimal("0"))
    increase = usage - (previous if card == previous_card else Decimal("0"))
    if previous_usage is None or increase <= 0:
        return integrity.save(transaction, validate=validate)
    with db.atomic():
        ensure_limit(transaction.account, increase)
        # Dentro de uma transação externa, as chaves estrangeiras seriam
        # conferidas só no commit, fora do tratamento de integridade.
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        return integrity.save(transaction, validate=validate)


def create_transaction(*, user, check_limit=True, **data):
    """Cria uma movimentação. `check_limit=False` é para lançamentos gerados
    automaticamente (recorrências), que não devem travar por falta de limite."""
    transaction = Transaction(user=user, **data)
    if transaction.type == Type.REFUND:
        raise ValidationError(
            {"type": "Estornos são registrados a partir da despesa original."}
        )
    if transaction.status not in Transaction.EFFECTIVE_STATUSES:
        raise ValidationError(
            {"status": "Novas movimentações devem ser realizadas ou pendentes."}
        )
    previous = (None, Decimal("0")) if check_limit else None
    return _validate_and_save(transaction, set(_INACTIVE_MESSAGES), previous)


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
        # Estornos devolvem limite, nunca o consomem.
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

    is_payment = (
        transaction.type == Type.TRANSFER and transaction.invoice_month is not None
    )
    if is_payment and (changed("type") or changed("destination_account")):
        raise ValidationError(PAYMENT_LOCKED)

    with db.atomic():
        old_card, old_usage = _limit_usage(transaction)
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

        # Mudar data, conta ou tipo de uma compra de cartão pode mudar a fatura;
        # parcelas e pagamentos mantêm a fatura que receberam.
        moves_invoice = (
            changed("transaction_date") or changed("account") or changed("type")
        ) and not (transaction.installment_purchase_id or is_payment)

        # O identificador do extrato só vale na conta em que foi importado.
        if changed("account"):
            transaction.external_id = ""
        if changed("destination_account"):
            transaction.destination_external_id = ""

        newly_assigned = set()
        for field, value in changes.items():
            if field in _INACTIVE_MESSAGES and getattr(transaction, field) != value:
                newly_assigned.add(field)
            setattr(transaction, field, value)
        if moves_invoice:
            transaction.invoice_month = None

        return _validate_and_save(transaction, newly_assigned, (old_card, old_usage))


def delete_transaction(*, transaction):
    if transaction.installment_purchase_id:
        raise ValidationError(INSTALLMENT_DELETE)
    if transaction.refunds.exists():
        raise ValidationError(HAS_REFUNDS)
    integrity.delete(transaction, in_use_message=HAS_REFUNDS)


MAX_BULK_DELETE = 100


def delete_transactions(*, user, ids):
    """Exclui várias movimentações do usuário, cada uma com as regras de sempre.

    Estornos saem antes, para que uma despesa estornada selecionada junto com
    os estornos também possa sair. Uma movimentação recusada não impede as
    demais: ela fica, e o motivo é devolvido. Ids alheios ou inexistentes são
    contados em `not_found`, sem revelar se existem.
    """
    items = list(Transaction.objects.filter(user=user, pk__in=ids))
    items.sort(key=lambda t: (t.type != Transaction.Type.REFUND, t.pk))
    deleted, failed = 0, []
    for item in items:
        try:
            with db.atomic():
                delete_transaction(transaction=item)
        except ValidationError as error:
            failed.append(
                {
                    "id": item.pk,
                    "description": item.description,
                    "reason": " ".join(error.messages),
                }
            )
        else:
            deleted += 1
    return {
        "deleted": deleted,
        "failed": failed,
        "not_found": len(set(ids)) - len(items),
    }


MAX_BULK_CATEGORIZE = 200
ALREADY_CATEGORIZED = "Esta movimentação já tem categoria."
NOT_CATEGORIZABLE = (
    "Só despesas e receitas avulsas recebem categoria por aqui: transferências, "
    "estornos e parcelas seguem suas próprias regras."
)


def categorize_transactions(*, user, items):
    """Dá categoria a movimentações que estão sem nenhuma.

    Cada item tem `id` e `category` (existente) ou `new_category` (nome, criada
    se ainda não existe). Movimentações que já ganharam categoria não são
    alteradas, para que uma sugestão antiga não sobrescreva uma escolha do
    usuário. Como na exclusão em lote, um item recusado não impede os demais.
    """
    ids = {item["id"] for item in items}
    updated, failed = 0, []
    with db.atomic():
        found = {
            t.pk: t
            for t in Transaction.objects.select_for_update().filter(
                user=user, pk__in=ids
            )
        }
        for item in items:
            transaction = found.get(item["id"])
            if transaction is None:
                continue
            try:
                with db.atomic():
                    if transaction.category_id:
                        raise ValidationError(ALREADY_CATEGORIZED)
                    if (
                        transaction.type not in (Type.EXPENSE, Type.INCOME)
                        or transaction.installment_purchase_id
                    ):
                        raise ValidationError(NOT_CATEGORIZABLE)
                    category = item.get("category") or categories.category_named(
                        user=user, name=item["new_category"], type=transaction.type
                    )
                    update_transaction(transaction=transaction, category=category)
            except ValidationError as error:
                transaction.refresh_from_db()
                failed.append(
                    {
                        "id": transaction.pk,
                        "description": transaction.description,
                        "reason": " ".join(error.messages),
                    }
                )
            else:
                updated += 1
    return {"updated": updated, "failed": failed, "not_found": len(ids) - len(found)}
