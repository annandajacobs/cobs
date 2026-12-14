"""Conciliação e sugestões para as linhas de um extrato. Só leitura.

Para cada linha nova, nesta ordem:

1. **Conciliar** com um lançamento que já existe na conta, com o mesmo sentido
   e valor: pendente (recorrência, parcela) a até 5 dias, ou realizado
   (digitado, "Pagar fatura", transferência vinda do outro extrato) a até 3. Em
   cartões, quando a fatura do arquivo é informada, ela tem prioridade sobre a
   data (parcelas vêm com a data da compra original).
2. **Pagar fatura**: saída igual ao valor em aberto de uma fatura de cartão.
3. **Transferência**: a mesma descrição já foi importada como transferência.
4. **Categoria**: a usada por último com a mesma descrição.

Nada é aplicado aqui: a prévia só sugere, e o usuário decide.
"""

import re
import unicodedata
from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce

from accounts import invoices
from accounts.models import Account
from config import schedule
from transactions.models import Transaction

Type = Transaction.Type
Status = Transaction.Status

PENDING_WINDOW = 5
PAID_WINDOW = 3
# Uma fatura costuma ser paga perto do vencimento; atrasos também acontecem.
PAY_BEFORE_CLOSING = 10
PAY_AFTER_DUE = 30
HISTORY_LIMIT = 3000
REFUND_DAYS = 180


def normalize(description):
    """Descrição sem acentos, números e pontuação (datas e códigos mudam)."""
    text = unicodedata.normalize("NFKD", description.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z]+", " ", text).split())


def side_filter(account, incoming):
    """Movimentações da conta naquele sentido ainda sem linha de extrato."""
    if incoming:
        return Q(
            account=account, type__in=[Type.INCOME, Type.REFUND], external_id=""
        ) | Q(
            destination_account=account,
            type=Type.TRANSFER,
            destination_external_id="",
        )
    return Q(account=account, type__in=[Type.EXPENSE, Type.TRANSFER], external_id="")


def _other_installment(line, item, invoice_month):
    """A linha é claramente de outra parcela da mesma compra?"""
    purchase = item.installment_purchase
    if purchase is None:
        return False
    if invoice_month and item.invoice_month != invoice_month:
        return True
    return any(
        int(total) == purchase.installment_count
        and int(number) != item.installment_number
        for number, total in re.findall(r"(\d{1,3})\s*/\s*(\d{1,3})", line.description)
    )


def find_matches(account, lines, local_date, invoice_month=None):
    """{índice da linha: movimentação}; cada movimentação serve a uma linha só.

    Os pares mais próximos em data são escolhidos primeiro e, no empate, o
    pendente, que é o que estava sendo esperado.
    """
    if not lines:
        return {}
    days = [line.date for line in lines.values()]
    start = schedule.local_noon(min(days) - timedelta(days=PENDING_WINDOW + 1))
    end = schedule.local_noon(max(days) + timedelta(days=PENDING_WINDOW + 1))
    period = Q(transaction_date__range=(start, end))
    if invoice_month:
        period |= Q(invoice_month=invoice_month)
    candidates = {
        incoming: list(
            Transaction.objects.filter(
                side_filter(account, incoming),
                period,
                status__in=Transaction.EFFECTIVE_STATUSES,
            )
            .select_related("installment_purchase")
            .order_by("transaction_date", "id")
        )
        for incoming in (True, False)
    }

    pairs = []
    for index, line in lines.items():
        for item in candidates[line.amount > 0]:
            if item.amount != abs(line.amount) or _other_installment(
                line, item, invoice_month
            ):
                continue
            distance = abs((local_date(item.transaction_date) - line.date).days)
            pending = item.status == Status.PENDING
            same_invoice = bool(invoice_month) and item.invoice_month == invoice_month
            if same_invoice or distance <= (PENDING_WINDOW if pending else PAID_WINDOW):
                order = (not same_invoice, distance, not pending, index, item.pk)
                pairs.append((order, index, item))

    matches, used = {}, set()
    for _order, index, item in sorted(pairs, key=lambda pair: pair[0]):
        if index not in matches and item.pk not in used:
            matches[index] = item
            used.add(item.pk)
    return matches


def find_invoice_payments(user, lines):
    """{índice da linha: (cartão, fatura)} para saídas que quitam uma fatura."""
    open_invoices = [
        (card, invoice)
        for card in Account.objects.filter(
            user=user, type=Account.Type.CREDIT_CARD, is_active=True
        )
        for invoice in reversed(invoices.invoices_of(card))
        if invoice["remaining"] > 0
    ]
    found = {}
    for index, line in lines.items():
        for position, (card, invoice) in enumerate(open_invoices):
            first = invoice["closing_date"] - timedelta(days=PAY_BEFORE_CLOSING)
            last = invoice["due_date"] + timedelta(days=PAY_AFTER_DUE)
            if -line.amount == invoice["remaining"] and first <= line.date <= last:
                found[index] = card, invoice
                del open_invoices[position]
                break
    return found


def refund_candidates(account, line):
    """Compras do cartão que este crédito pode estar estornando.

    As de descrição parecida vêm primeiro; devolve também se a primeira bate.
    """
    purchases = (
        Transaction.objects.filter(
            account=account,
            type=Type.EXPENSE,
            status=Status.PAID,
            amount__gte=line.amount,
            transaction_date__lte=schedule.local_noon(line.date + timedelta(days=1)),
            transaction_date__gte=schedule.local_noon(
                line.date - timedelta(days=REFUND_DAYS)
            ),
        )
        .annotate(
            refunded=Coalesce(
                Sum(
                    "refunds__amount",
                    filter=Q(refunds__status__in=Transaction.EFFECTIVE_STATUSES),
                ),
                Value(Decimal("0")),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            )
        )
        .order_by("-transaction_date", "-id")[:200]
    )
    words = set(normalize(line.description).split()) - {"estorno", "de", "compra"}

    def similar(purchase):
        return bool(words) and words <= set(normalize(purchase.description).split())

    available = [p for p in purchases if p.amount - p.refunded >= line.amount]
    available.sort(key=lambda p: not similar(p))
    return available[:10], bool(available) and similar(available[0])


class History:
    """O que o usuário fez antes com cada descrição."""

    def __init__(self, user, account):
        self.categories = {}
        rows = (
            Transaction.objects.filter(
                user=user,
                category__is_active=True,
                type__in=[Type.INCOME, Type.EXPENSE],
            )
            .order_by("-transaction_date", "-id")
            .values_list("description", "type", "category_id")[:HISTORY_LIMIT]
        )
        for description, kind, category in rows:
            self.categories.setdefault((normalize(description), kind), category)

        self.transfers = {}
        imported = (
            Transaction.objects.filter(
                Q(account=account) & ~Q(external_id="")
                | Q(destination_account=account) & ~Q(destination_external_id=""),
                type=Type.TRANSFER,
                account__is_active=True,
                destination_account__is_active=True,
            )
            .exclude(destination_account__type=Account.Type.CREDIT_CARD)
            .order_by("-transaction_date", "-id")
            .values_list("description", "account_id", "destination_account_id")
        )
        for description, source, destination in imported[:HISTORY_LIMIT]:
            incoming = destination == account.pk
            other = source if incoming else destination
            self.transfers.setdefault((normalize(description), incoming), other)

    def category(self, description, kind):
        key = normalize(description)
        return self.categories.get((key, kind)) if key else None

    def counterpart(self, description, incoming):
        key = normalize(description)
        return self.transfers.get((key, incoming)) if key else None
