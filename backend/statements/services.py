"""Importação de extratos (OFX ou CSV) em contas e cartões, em duas etapas.

A prévia lê o arquivo, sugere o que fazer com cada linha e não grava nada. A
confirmação recebe as decisões do usuário e as executa por meio dos mesmos
services da digitação manual:

- `create`: nova despesa ou receita, numa categoria existente ou numa nova,
  criada junto com a importação (por exemplo, sugerida pelo assistente);
- `match`: liga a linha a um lançamento existente (um pendente passa a
  realizado na data do extrato), sem criar outro;
- `transfer`: transferência entre contas próprias, lançada uma vez só;
- `invoice`: pagamento da fatura de um cartão;
- `refund`: estorno de uma compra, em extratos de cartão.

Cada linha guarda um identificador por conta, então importar o mesmo período
de novo não duplica.
"""

from collections import Counter
from dataclasses import replace

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.db.models import Q
from django.utils import timezone

from accounts import invoices
from accounts.models import Account
from categories import services as categories
from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from . import common, matching, ofx, tabular

NEW, IMPORTED, MATCH = "new", "imported", "match"
DUPLICATE = "possible_duplicate"
LINE_STATUSES = [
    (NEW, "Novo"),
    (IMPORTED, "Já importado"),
    (MATCH, "Já lançado"),
    (DUPLICATE, "Possível duplicata"),
]

CREATE, RECONCILE, TRANSFER, INVOICE = "create", "match", "transfer", "invoice"
REFUND = "refund"
ACTIONS = [
    (CREATE, "Criar"),
    (RECONCILE, "Conciliar"),
    (TRANSFER, "Transferência"),
    (INVOICE, "Pagamento de fatura"),
    (REFUND, "Estorno"),
]

Type = Transaction.Type
Status = Transaction.Status

CARD_FILE = "Este é um extrato de cartão. Escolha o cartão."
BANK_FILE = "Este é um extrato de conta. Escolha uma conta, não um cartão."
CARD_ONLY = "Apenas extratos de cartão têm fatura ou estorno."
NOT_REFUND = "Só um crédito no cartão pode ser um estorno de compra."
CARD_CREDIT = (
    "Um crédito no cartão é um estorno ou um pagamento: escolha qual, ou desmarque."
)
INACTIVE = "Não é possível utilizar uma conta inativa."
NOT_MATCHABLE = (
    "O lançamento escolhido para conciliar mudou ou não corresponde a esta linha. "
    "Leia o extrato novamente."
)
INVOICE_MISMATCH = "O valor não corresponde ao que está em aberto na fatura."
INVOICE_INCOMING = "Só uma saída pode pagar uma fatura."
BAD_COUNTERPART = "Escolha outra conta sua, que não seja cartão, para a transferência."


def _check_account(account):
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


def _read(account, content, columns):
    try:
        if ofx.is_ofx(content):
            lines = ofx.parse(content)
            card_file = ofx.is_card(content)
            if card_file != account.is_card:
                message = CARD_FILE if card_file else BANK_FILE
                raise ValidationError({"account": message})
            return lines
        return tabular.parse(content, columns)
    except tabular.UnknownColumns as error:
        raise ValidationError({"file": str(error), "columns": error.columns}) from error
    except common.ParseError as error:
        raise ValidationError({"file": str(error)}) from error


def _imported_elsewhere(account, lines):
    """Contagem de (dia, valor com sinal) já importado por *outras* linhas.

    Acontece ao importar o mesmo período em outro formato (OFX e depois CSV),
    com identificadores diferentes.
    """
    ids = [line.external_id for line in lines]
    start = schedule.local_noon(min(line.date for line in lines)).replace(hour=0)
    end = schedule.local_noon(max(line.date for line in lines)).replace(hour=23)
    period = Q(transaction_date__range=(start, end))
    found = Counter()
    source = Transaction.objects.filter(period, account=account).exclude(
        external_id__in=[*ids, ""]
    )
    for moment, amount, kind in source.values_list(
        "transaction_date", "amount", "type"
    ):
        incoming = kind in (Type.INCOME, Type.REFUND)
        found[_local_date(moment), amount if incoming else -amount] += 1
    destination = Transaction.objects.filter(
        period, destination_account=account
    ).exclude(destination_external_id__in=[*ids, ""])
    for moment, amount in destination.values_list("transaction_date", "amount"):
        found[_local_date(moment), amount] += 1
    return found


def preview(*, account, content, invert=False, columns=None, invoice_month=None):
    """Linhas do extrato com a situação e a sugestão de cada uma.

    `invert` troca o sinal dos valores (há arquivos de cartão com as compras
    positivas). `invoice_month` diz de qual fatura é o arquivo.
    """
    _check_account(account)
    if invoice_month and not account.is_card:
        raise ValidationError({"invoice_month": CARD_ONLY})
    lines = _read(account, content, columns)
    if invert:
        # O identificador continua o do arquivo: inverter não duplica.
        lines = [replace(line, amount=-line.amount) for line in lines]

    imported = _imported_ids(account, [line.external_id for line in lines])
    pending = {
        index: line
        for index, line in enumerate(lines)
        if line.external_id not in imported
    }
    matches = matching.find_matches(account, pending, _local_date, invoice_month)
    unmatched = {i: line for i, line in pending.items() if i not in matches}
    payments = (
        {}
        if account.is_card
        else matching.find_invoice_payments(account.user, unmatched)
    )
    history = matching.History(account.user, account)
    elsewhere = _imported_elsewhere(account, lines)

    result = []
    for index, line in enumerate(lines):
        incoming = line.amount > 0
        kind = Type.INCOME if incoming else Type.EXPENSE
        card_credit = account.is_card and incoming
        row = {
            "external_id": line.external_id,
            "date": line.date,
            "amount": abs(line.amount),
            "type": kind,
            "description": line.description,
            "status": IMPORTED if line.external_id in imported else NEW,
            # Um crédito no cartão não tem ação óbvia: o usuário escolhe.
            "suggested_action": None if card_credit else CREATE,
            "match": None,
            "invoice": None,
            "refunds": [],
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
        if elsewhere[line.date, line.amount]:
            elsewhere[line.date, line.amount] -= 1
            row["status"] = DUPLICATE
        if card_credit:
            candidates, similar = matching.refund_candidates(account, line)
            row["refunds"] = [
                {
                    "id": item.pk,
                    "description": item.description,
                    "date": _local_date(item.transaction_date),
                    "amount": item.amount,
                }
                for item in candidates
            ]
            if similar:
                row["suggested_action"] = REFUND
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
        elif not account.is_card and (
            other := history.counterpart(line.description, incoming)
        ):
            row.update(suggested_action=TRANSFER, suggested_account=other)
    return result


def _side(line):
    """(é entrada?, campo do identificador numa transferência nova)."""
    incoming = line["type"] == Type.INCOME
    return incoming, "destination_external_id" if incoming else "external_id"


def _category(user, line):
    name = line.get("new_category")
    if not name:
        return line.get("category")
    return categories.category_named(user=user, name=name, type=line["type"])


def _create(user, account, line, invoice_month):
    if account.is_card and line["type"] == Type.INCOME:
        raise ValidationError(CARD_CREDIT)
    transactions.create_transaction(
        user=user,
        account=account,
        category=_category(user, line),
        type=line["type"],
        description=line["description"],
        amount=line["amount"],
        transaction_date=schedule.local_noon(line["date"]),
        status=Status.PAID,
        external_id=line["external_id"],
        invoice_month=invoice_month,
        # A compra já aconteceu: o limite não a impede.
        check_limit=False,
    )


def _refund(account, line, invoice_month):
    original = line.get("transaction")
    if (
        not account.is_card
        or line["type"] != Type.INCOME
        or original is None
        or original.account_id != account.pk
    ):
        raise ValidationError(NOT_REFUND)
    refund = transactions.refund_transaction(
        original=original,
        amount=line["amount"],
        transaction_date=schedule.local_noon(line["date"]),
        description=line["description"],
    )
    extra = {"external_id": line["external_id"]}
    if invoice_month:
        extra["invoice_month"] = invoice_month
    Transaction.objects.filter(pk=refund.pk).update(**extra)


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
        changes = {"status": Status.PAID, field: line["external_id"]}
        # No cartão a data não muda: ela definiria outra fatura, e a da parcela
        # no extrato é a da compra original.
        if not account.is_card:
            changes["transaction_date"] = schedule.local_noon(line["date"])
        transactions.update_transaction(transaction=target, **changes)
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
    if account.is_card:
        if not incoming:
            raise ValidationError(BAD_COUNTERPART)
        # Pagamento visto pelo lado do cartão: se quita uma fatura, é vinculado.
        for invoice in reversed(invoices.invoices_of(account)):
            if invoice["remaining"] == line["amount"]:
                payment = invoices.pay_invoice(
                    card=account,
                    month=invoice["month"],
                    from_account=other,
                    payment_date=schedule.local_noon(line["date"]),
                )
                Transaction.objects.filter(pk=payment.pk).update(
                    **{field: line["external_id"]}
                )
                return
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
    if account.is_card or line["type"] != Type.EXPENSE:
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


def import_lines(*, user, account, lines, invoice_month=None):
    """Executa as decisões do usuário. Tudo ou nada.

    Linhas já importadas são puladas, então repetir a requisição é seguro.
    """
    _check_account(account)
    if invoice_month and not account.is_card:
        raise ValidationError({"invoice_month": CARD_ONLY})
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
                elif action == REFUND:
                    _refund(account, line, invoice_month)
                else:
                    _create(user, account, line, invoice_month)
            except ValidationError as error:
                raise ValidationError(
                    f"{line['description']}: {' '.join(error.messages)}"
                ) from error
            seen.add(line["external_id"])
            result["matched" if action == RECONCILE else "created"] += 1
    return result
