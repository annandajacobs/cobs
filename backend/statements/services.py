"""Importação de extratos em contas, em duas etapas.

A prévia lê o arquivo, sugere o que fazer com cada linha e não grava nada. A
confirmação recebe as decisões do usuário e as executa por meio dos mesmos
services da digitação manual:

- `create`: nova despesa ou receita;
- `match`: liga a linha a um lançamento existente (um pendente passa a
  realizado na data do extrato), sem criar outro;
- `transfer`: transferência entre contas próprias, lançada uma vez só;
- `invoice`: pagamento da fatura de um cartão.

Cada linha guarda um identificador por conta, então importar o mesmo período
de novo não duplica.
"""

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.utils import timezone

from accounts import invoices
from accounts.models import Account
from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from . import matching, ofx

NEW, IMPORTED, MATCH = "new", "imported", "match"
LINE_STATUSES = [
    (NEW, "Novo"),
    (IMPORTED, "Já importado"),
    (MATCH, "Já lançado"),
]

CREATE, RECONCILE, TRANSFER, INVOICE = "create", "match", "transfer", "invoice"
ACTIONS = [
    (CREATE, "Criar"),
    (RECONCILE, "Conciliar"),
    (TRANSFER, "Transferência"),
    (INVOICE, "Pagamento de fatura"),
]

Type = Transaction.Type
Status = Transaction.Status

CARD_ACCOUNT = "Faturas de cartão ainda não podem ser importadas."
INACTIVE = "Não é possível utilizar uma conta inativa."
NOT_MATCHABLE = (
    "O lançamento escolhido para conciliar mudou ou não corresponde a esta linha. "
    "Leia o extrato novamente."
)
INVOICE_MISMATCH = "O valor não corresponde ao que está em aberto na fatura."
INVOICE_INCOMING = "Só uma saída pode pagar uma fatura."
BAD_COUNTERPART = "Escolha outra conta sua, que não seja cartão, para a transferência."


def _check_account(account):
    if account.is_card:
        raise ValidationError({"account": CARD_ACCOUNT})
    if not account.is_active:
        raise ValidationError({"account": INACTIVE})


def _local_date(moment):
    return timezone.localtime(moment).date()


def _imported_ids(account, external_ids):
    source = Transaction.objects.filter(account=account, external_id__in=external_ids)
    destination = Transaction.objects.filter(
        destination_account=account, destination_external_id__in=external_ids
    )
    return set(source.values_list("external_id", flat=True)) | set(
        destination.values_list("destination_external_id", flat=True)
    )


def preview(*, account, content):
    """Linhas do extrato com a situação e a sugestão de cada uma."""
    _check_account(account)
    try:
        lines = ofx.parse(content)
    except ofx.OFXError as error:
        raise ValidationError({"file": str(error)}) from error

    imported = _imported_ids(account, [line.external_id for line in lines])
    pending = {
        index: line
        for index, line in enumerate(lines)
        if line.external_id not in imported
    }
    matches = matching.find_matches(account, pending, _local_date)
    unmatched = {i: line for i, line in pending.items() if i not in matches}
    payments = matching.find_invoice_payments(account.user, unmatched)
    history = matching.History(account.user, account)

    result = []
    for index, line in enumerate(lines):
        incoming = line.amount > 0
        kind = Type.INCOME if incoming else Type.EXPENSE
        row = {
            "external_id": line.external_id,
            "date": line.date,
            "amount": abs(line.amount),
            "type": kind,
            "description": line.description,
            "status": IMPORTED if line.external_id in imported else NEW,
            "suggested_action": CREATE,
            "match": None,
            "invoice": None,
            "suggested_category": None,
            "suggested_account": None,
        }
        result.append(row)
        if row["status"] == IMPORTED:
            continue
        if index in matches:
            found = matches[index]
            row.update(status=MATCH, suggested_action=RECONCILE)
            row["match"] = {
                "id": found.pk,
                "description": found.description,
                "date": _local_date(found.transaction_date),
                "status": found.status,
            }
            continue
        row["suggested_category"] = history.category(line.description, kind)
        if index in payments:
            card, invoice = payments[index]
            row["suggested_action"] = INVOICE
            row["invoice"] = {
                "card": card.pk,
                "card_name": card.name,
                "month": invoice["month"],
            }
        elif other := history.counterpart(line.description, incoming):
            row.update(suggested_action=TRANSFER, suggested_account=other)
    return result


def _side(line):
    """(é entrada?, campo do identificador numa transferência nova)."""
    incoming = line["type"] == Type.INCOME
    return incoming, "destination_external_id" if incoming else "external_id"


def _create(user, account, line):
    transactions.create_transaction(
        user=user,
        account=account,
        category=line.get("category"),
        type=line["type"],
        description=line["description"],
        amount=line["amount"],
        transaction_date=schedule.local_noon(line["date"]),
        status=Status.PAID,
        external_id=line["external_id"],
    )


def _reconcile(account, line):
    incoming, _ = _side(line)
    # A linha fica bloqueada: o outro extrato pode conciliar a mesma transferência.
    target = (
        Transaction.objects.select_for_update(of=("self",))
        .filter(
            matching.side_filter(account, incoming),
            pk=getattr(line.get("transaction"), "pk", None),
            amount=line["amount"],
            status__in=Transaction.EFFECTIVE_STATUSES,
        )
        .first()
    )
    if target is None:
        raise ValidationError(NOT_MATCHABLE)
    on_destination = target.destination_account_id == account.pk
    field = "destination_external_id" if on_destination else "external_id"
    if target.status == Status.PENDING:
        transactions.update_transaction(
            transaction=target,
            status=Status.PAID,
            transaction_date=schedule.local_noon(line["date"]),
            **{field: line["external_id"]},
        )
    else:
        # Já realizado: só passa a ser reconhecido; nada mais muda.
        Transaction.objects.filter(pk=target.pk).update(
            **{field: line["external_id"]}, updated_at=timezone.now()
        )


def _transfer(user, account, line):
    other = line.get("counterpart")
    if other is None or other.pk == account.pk or other.is_card:
        raise ValidationError(BAD_COUNTERPART)
    incoming, field = _side(line)
    transactions.create_transaction(
        user=user,
        account=other if incoming else account,
        destination_account=account if incoming else other,
        type=Type.TRANSFER,
        description=line["description"],
        amount=line["amount"],
        transaction_date=schedule.local_noon(line["date"]),
        status=Status.PAID,
        **{field: line["external_id"]},
    )


def _pay_invoice(account, line):
    card, month = line.get("card"), line.get("month")
    if line["type"] != Type.EXPENSE:
        raise ValidationError(INVOICE_INCOMING)
    if card is None or month is None or not card.is_card:
        raise ValidationError(invoices.NOT_A_CARD)
    Account.objects.select_for_update().get(pk=card.pk)
    if invoices.invoice_of(card, month)["remaining"] != line["amount"]:
        raise ValidationError(INVOICE_MISMATCH)
    payment = invoices.pay_invoice(
        card=card,
        month=month,
        from_account=account,
        payment_date=schedule.local_noon(line["date"]),
    )
    Transaction.objects.filter(pk=payment.pk).update(external_id=line["external_id"])


def import_lines(*, user, account, lines):
    """Executa as decisões do usuário. Tudo ou nada.

    Linhas já importadas são puladas, então repetir a requisição é seguro.
    """
    _check_account(account)
    result = {"created": 0, "matched": 0, "skipped": 0}
    with db.atomic():
        # Importações simultâneas na mesma conta são processadas uma a uma.
        Account.objects.select_for_update().get(pk=account.pk)
        seen = _imported_ids(account, [line["external_id"] for line in lines])
        for line in lines:
            if line["external_id"] in seen:
                result["skipped"] += 1
                continue
            action = line.get("action", CREATE)
            try:
                if action == RECONCILE:
                    _reconcile(account, line)
                elif action == TRANSFER:
                    _transfer(user, account, line)
                elif action == INVOICE:
                    _pay_invoice(account, line)
                else:
                    _create(user, account, line)
            except ValidationError as error:
                raise ValidationError(
                    f"{line['description']}: {' '.join(error.messages)}"
                ) from error
            seen.add(line["external_id"])
            result["matched" if action == RECONCILE else "created"] += 1
    return result
