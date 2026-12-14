"""Leitura de extratos CSV. Sem acesso ao banco.

Não há padrão entre bancos: o separador, os nomes das colunas, o formato da
data e o dos valores variam. As colunas são reconhecidas pelo cabeçalho; se
não forem, o usuário as indica.
"""

import csv
import io
import re
import unicodedata
from datetime import date
from decimal import InvalidOperation

from . import common

NOT_CSV = "O arquivo não parece ser um extrato CSV ou OFX."
NO_COLUMNS = (
    "Não reconheci as colunas deste CSV. Indique a data, o valor e a descrição."
)

# Nomes aceitos para cada coluna, do mais específico para o mais genérico.
NAMES = {
    "date": ["data lancamento", "data da compra", "data mov", "data", "date"],
    "amount": ["valor r", "valor", "amount", "quantia"],
    "credit": ["credito", "entrada"],
    "debit": ["debito", "saida"],
    "description": [
        "descricao",
        "historico",
        "lancamento",
        "title",
        "titulo",
        "estabelecimento",
        "description",
        "memo",
        "detalhe",
    ],
    "id": ["identificador", "id da transacao", "id"],
}


class UnknownColumns(common.ParseError):
    def __init__(self, columns):
        super().__init__(NO_COLUMNS)
        self.columns = columns


def _key(name):
    text = unicodedata.normalize("NFKD", name.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z]+", " ", text).split())


def _rows(content):
    if b"\x00" in content or content.startswith(b"%PDF"):
        raise common.ParseError(NOT_CSV)
    text = common.decode(content)
    sample = text[:4000]
    delimiter = max(";\t,", key=sample.count)
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error:
        raise common.ParseError(NOT_CSV) from None
    return [[cell.strip() for cell in row] for row in rows if any(row)]


def _detect(header):
    keys = [_key(name) for name in header]
    found = {}
    for field, names in NAMES.items():
        for name in names:
            if name in keys and keys.index(name) not in found.values():
                found[field] = keys.index(name)
                break
    return found


def _complete(found):
    value = "amount" in found or {"credit", "debit"} <= found.keys()
    return value and "date" in found and "description" in found


def _find_header(rows, chosen):
    """(posição, colunas). Alguns bancos escrevem um título antes do cabeçalho."""
    for position, row in enumerate(rows[:20]):
        if chosen:
            if all(name in row for name in chosen.values()):
                found = _detect(row)
                found.pop("credit", None)
                found.pop("debit", None)
                found.update({k: row.index(v) for k, v in chosen.items()})
                return position, found
        elif _complete(found := _detect(row)):
            return position, found
    # O cabeçalho provável é a primeira linha com o maior número de colunas.
    widest = max(rows[:20], key=len, default=[])
    raise UnknownColumns([name for name in widest if name])


def _date(value):
    value = value.split(" ")[0].split("T")[0]
    if match := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value):
        year, month, day = match.groups()
    elif match := re.fullmatch(r"(\d{2})[/.-](\d{2})[/.-](\d{2}|\d{4})", value):
        day, month, year = match.groups()
        year = f"20{year}" if len(year) == 2 else year
    else:
        raise ValueError
    return date(int(year), int(month), int(day))


def parse(content, columns=None):
    """Lançamentos do CSV. `columns` mapeia date/amount/description a cabeçalhos."""
    rows = _rows(content)
    if len(rows) < 2:
        raise common.ParseError(NOT_CSV)
    position, found = _find_header(rows, columns or {})

    def cell(row, field):
        index = found.get(field)
        return row[index] if index is not None and index < len(row) else ""

    entries = []
    for number, row in enumerate(rows[position + 1 :], start=1):
        if not cell(row, "date"):  # linhas de saldo ou total
            continue
        try:
            day = _date(cell(row, "date"))
            if "amount" in found:
                amount = common.parse_amount(cell(row, "amount"))
            else:
                credit = common.parse_amount(cell(row, "credit") or "0")
                debit = common.parse_amount(cell(row, "debit") or "0")
                amount = abs(credit) - abs(debit)
        except (ValueError, InvalidOperation):
            raise common.ParseError(common.BAD_LINE.format(number=number)) from None
        description = common.clean_description(cell(row, "description"))
        entries.append((cell(row, "id"), day, amount, description))
    return common.build_lines(entries)
