"""Importação de extratos em contas, em duas etapas.

A prévia lê o arquivo e não grava nada. A confirmação recebe as linhas que o
usuário escolheu e as cria como movimentações realizadas, por meio dos mesmos
services da digitação manual. Cada linha guarda um `external_id`, único por
conta, então importar o mesmo período de novo não duplica.
"""

from collections import Counter

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.db.models import Q
from django.utils import timezone

from accounts.models import Account
from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from . import ofx

NEW, IMPORTED, DUPLICATE = "new", "imported", "possible_duplicate"
LINE_STATUSES = [
    (NEW, "Novo"),
    (IMPORTED, "Já importado"),
    (DUPLICATE, "Possível duplicata"),
]

Type = Transaction.Type

CARD_ACCOUNT = "Faturas de cartão ainda não podem ser importadas."
INACTIVE = "Não é possível utilizar uma conta inativa."


def _check_account(account):
    if account.is_card:
        raise ValidationError({"account": CARD_ACCOUNT})
    if not account.is_active:
        raise ValidationError({"account": INACTIVE})


def _imported_ids(account, external_ids):
    return set(
        Transaction.objects.filter(
            account=account, external_id__in=external_ids
        ).values_list("external_id", flat=True)
    )


def _manual_entries(account, days):
    """Contagem de (dia, valor com sinal) do que já foi lançado sem extrato.

    Inclui transferências nos dois sentidos, para não sugerir de novo o que foi
    registrado como transferência.
    """
    rows = (
        Transaction.objects.filter(
            Q(account=account) | Q(destination_account=account),
            external_id="",
            status__in=Transaction.EFFECTIVE_STATUSES,
            transaction_date__gte=schedule.local_noon(min(days)).replace(hour=0),
            transaction_date__lte=schedule.local_noon(max(days)).replace(hour=23),
        )
        .values_list("transaction_date", "amount", "type", "destination_account")
        .order_by()
    )
    found = Counter()
    for moment, amount, kind, destination in rows:
        incoming = kind in (Type.INCOME, Type.REFUND) or destination == account.pk
        day = timezone.localtime(moment).date()
        found[day, amount if incoming else -amount] += 1
    return found


def preview(*, account, content):
    """Linhas do extrato com a situação de cada uma na conta."""
    _check_account(account)
    try:
        lines = ofx.parse(content)
    except ofx.OFXError as error:
        raise ValidationError({"file": str(error)}) from error

    imported = _imported_ids(account, [line.external_id for line in lines])
    manual = _manual_entries(account, [line.date for line in lines])
    result = []
    for line in lines:
        key = line.date, line.amount
        if line.external_id in imported:
            status = IMPORTED
        elif manual[key]:
            manual[key] -= 1  # cada lançamento manual explica uma linha só
            status = DUPLICATE
        else:
            status = NEW
        result.append(
            {
                "external_id": line.external_id,
                "date": line.date,
                "amount": abs(line.amount),
                "type": Type.INCOME if line.amount > 0 else Type.EXPENSE,
                "description": line.description,
                "status": status,
            }
        )
    return result


def import_lines(*, user, account, lines):
    """Cria as movimentações escolhidas. Tudo ou nada.

    Linhas já importadas são puladas, então repetir a requisição é seguro.
    """
    _check_account(account)
    with db.atomic():
        # Importações simultâneas na mesma conta são processadas uma a uma.
        Account.objects.select_for_update().get(pk=account.pk)
        seen = _imported_ids(account, [line["external_id"] for line in lines])
        created = skipped = 0
        for line in lines:
            if line["external_id"] in seen:
                skipped += 1
                continue
            try:
                transactions.create_transaction(
                    user=user,
                    account=account,
                    category=line.get("category"),
                    type=line["type"],
                    description=line["description"],
                    amount=line["amount"],
                    transaction_date=schedule.local_noon(line["date"]),
                    status=Transaction.Status.PAID,
                    external_id=line["external_id"],
                )
            except ValidationError as error:
                raise ValidationError(
                    f"{line['description']}: {' '.join(error.messages)}"
                ) from error
            seen.add(line["external_id"])
            created += 1
    return {"created": created, "skipped": skipped}
