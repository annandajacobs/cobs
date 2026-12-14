"""Calendário e divisão de valores usados por recorrências e parcelamentos.

Funções puras, sem acesso ao banco.
"""

import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone

DAILY = "daily"
WEEKLY = "weekly"
MONTHLY = "monthly"
YEARLY = "yearly"
CENT = Decimal("0.01")


def add_months(day, months):
    """Soma meses mantendo o dia, limitado ao último dia do mês de destino.

    Sempre parte da data original (âncora): 31/01 + 1 = 28/02 (ou 29/02) e
    31/01 + 2 = 31/03, sem "encolher" o dia a cada mês.
    """
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def nth_occurrence(start, frequency, n):
    """Data da n-ésima ocorrência (n = 0 é a própria data inicial)."""
    if frequency == DAILY:
        return start + timedelta(days=n)
    if frequency == WEEKLY:
        return start + timedelta(weeks=n)
    if frequency == MONTHLY:
        return add_months(start, n)
    if frequency == YEARLY:
        return add_months(start, 12 * n)
    raise ValueError(f"Frequência desconhecida: {frequency}")


def first_occurrence_from(start, frequency, earliest):
    """Primeira ocorrência da série que cai em `earliest` ou depois."""
    n = 0
    if frequency in (DAILY, WEEKLY) and earliest > start:
        step = 1 if frequency == DAILY else 7
        n = (earliest - start).days // step
    elif frequency in (MONTHLY, YEARLY) and earliest > start:
        months = (earliest.year - start.year) * 12 + earliest.month - start.month
        n = max(0, months - 1) // (12 if frequency == YEARLY else 1)
    while (day := nth_occurrence(start, frequency, n)) < earliest:
        n += 1
    return day


def split_amount(total, parts):
    """Divide `total` em `parts` valores de centavos inteiros.

    Os centavos que sobram da divisão vão para as primeiras parcelas, então a
    soma é sempre exatamente o total: R$ 100,00 / 3 = 33,34 + 33,33 + 33,33.
    """
    cents = int((Decimal(total) * 100).to_integral_value())
    base, remainder = divmod(cents, parts)
    return [
        (Decimal(base + (1 if i < remainder else 0)) / 100).quantize(CENT)
        for i in range(parts)
    ]


def local_noon(day):
    """Meio-dia no fuso local: a data não muda ao converter para outros fusos."""
    return timezone.make_aware(datetime(day.year, day.month, day.day, 12))


def first_of_month(day):
    return day.replace(day=1)


def invoice_month(day, closing_day):
    """Mês de referência da fatura que recebe uma compra feita em `day`.

    A fatura é identificada pelo mês em que fecha. Compras até o dia do
    fechamento (inclusive) entram na fatura que fecha naquele mês; as seguintes,
    na fatura do mês seguinte.
    """
    month = first_of_month(day)
    return month if day.day <= closing_day else add_months(month, 1)


def closing_date(month, closing_day):
    """Dia em que a fatura de `month` fecha (o fechamento vai de 1 a 28)."""
    return date(month.year, month.month, closing_day)


def due_date(month, closing_day, due_day):
    """Vencimento da fatura de `month`.

    Se o dia de vencimento é posterior ao fechamento, vence no mesmo mês;
    caso contrário, no mês seguinte (fecha dia 25, vence dia 5 do mês seguinte).
    """
    base = month if due_day > closing_day else add_months(month, 1)
    return date(base.year, base.month, due_day)
