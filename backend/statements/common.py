"""O que os leitores de extrato têm em comum. Funções puras."""

import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_LINES = 2000
MAX_DESCRIPTION = 200

EMPTY = "O extrato não tem lançamentos."
TOO_LONG = f"O extrato tem mais de {MAX_LINES} lançamentos. Exporte um período menor."
BAD_LINE = "O lançamento {number} do extrato está sem data ou valor válido."


class ParseError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    external_id: str
    date: date
    amount: Decimal  # como veio no arquivo: positivo ou negativo
    description: str


def decode(content):
    """Bancos brasileiros usam UTF-8 ou Windows-1252."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def parse_amount(value):
    """Aceita `-1234.56`, `-1.234,56`, `R$ 1.234,56` e `1,234.56`."""
    value = value.replace("R$", "").replace("\xa0", "").replace(" ", "")
    value = value.replace("−", "-")
    if "," in value and value.rfind(",") > value.rfind("."):  # vírgula decimal
        value = value.replace(".", "").replace(",", ".")
    else:
        value = value.replace(",", "")
    amount = Decimal(value)
    if not amount.is_finite() or abs(amount) >= Decimal("1e12"):
        raise InvalidOperation
    return amount.quantize(Decimal("0.01"))


def clean_description(text):
    return " ".join(text.split())[:MAX_DESCRIPTION] or "Lançamento do extrato"


def build_lines(entries):
    """Linhas com identificador estável, a partir de (id, data, valor, descrição).

    O identificador do banco sozinho não basta: há bancos que o repetem. Sem
    ele, a descrição entra no lugar. Assim o identificador não depende das
    outras linhas do arquivo (períodos sobrepostos), salvo linhas idênticas.
    Valores zero são ignorados.
    """
    lines, repeated = [], Counter()
    for bank_id, day, amount, description in entries:
        if not amount:
            continue
        key = bank_id[:100] or (
            "sem-id-" + hashlib.sha256(description.encode()).hexdigest()[:16]
        )
        external_id = f"{key}:{day:%Y%m%d}:{amount}"
        repeated[external_id] += 1
        if repeated[external_id] > 1:
            external_id = f"{external_id}#{repeated[external_id]}"
        lines.append(Line(external_id, day, amount, description))
    if not lines:
        raise ParseError(EMPTY)
    if len(lines) > MAX_LINES:
        raise ParseError(TOO_LONG)
    return lines
