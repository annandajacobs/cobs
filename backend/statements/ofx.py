"""Leitura de extratos OFX. Funções puras, sem acesso ao banco.

O OFX 1.x é SGML (as tags de valor não são fechadas) e o 2.x é XML; a leitura
por blocos `<STMTTRN>` atende os dois sem um interpretador de XML, o que também
evita os riscos de entidades externas em arquivos enviados pelo usuário.
"""

import hashlib
import html
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_LINES = 2000
MAX_DESCRIPTION = 200

NOT_OFX = "O arquivo não parece ser um extrato OFX."
CREDIT_CARD = "Faturas de cartão ainda não podem ser importadas."
MANY_ACCOUNTS = "O arquivo tem mais de uma conta. Exporte uma conta por vez."
EMPTY = "O extrato não tem lançamentos."
TOO_LONG = f"O extrato tem mais de {MAX_LINES} lançamentos. Exporte um período menor."
BAD_LINE = "O lançamento {number} do extrato está sem data ou valor válido."


class OFXError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    external_id: str
    date: date
    amount: Decimal  # positivo: entrada; negativo: saída
    description: str


def decode(content):
    """Bancos brasileiros usam UTF-8 ou Windows-1252."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def _tag(block, name):
    match = re.search(rf"<{name}>([^<\r\n]*)", block, re.IGNORECASE)
    return html.unescape(match[1]).strip() if match else ""


def _date(value):
    # AAAAMMDD, opcionalmente seguido de hora e fuso; vale o dia do extrato.
    if not re.match(r"\d{8}", value):
        raise ValueError
    return date(int(value[:4]), int(value[4:6]), int(value[6:8]))


def _amount(value):
    value = value.replace(" ", "")
    if "," in value:  # alguns bancos usam vírgula decimal
        value = value.replace(".", "").replace(",", ".")
    amount = Decimal(value)
    if not amount.is_finite() or abs(amount) >= Decimal("1e12"):
        raise InvalidOperation
    return amount.quantize(Decimal("0.01"))


def _description(block):
    name, memo = _tag(block, "NAME"), _tag(block, "MEMO")
    if name and memo and name.lower() not in memo.lower():
        text = f"{name} - {memo}"
    else:
        text = memo or name or "Lançamento do extrato"
    return " ".join(text.split())[:MAX_DESCRIPTION]


def _external_id(fitid, day, amount, description):
    """Identificador estável entre arquivos com períodos sobrepostos.

    O `FITID` sozinho não basta: há bancos que o repetem. Sem `FITID`, a
    descrição entra no lugar dele.
    """
    key = fitid[:100] or (
        "sem-id-" + hashlib.sha256(description.encode()).hexdigest()[:16]
    )
    return f"{key}:{day:%Y%m%d}:{amount}"


def parse(content):
    """Lançamentos de um extrato de conta, na ordem do arquivo.

    Lançamentos de valor zero são ignorados.
    """
    text = decode(content)
    upper = text.upper()
    if "<OFX>" not in upper:
        raise OFXError(NOT_OFX)
    if "<CCSTMTRS>" in upper:
        raise OFXError(CREDIT_CARD)
    if upper.count("<STMTRS>") > 1:
        raise OFXError(MANY_ACCOUNTS)

    # Cada bloco termina no fechamento, no próximo lançamento ou no fim da lista.
    blocks = re.findall(
        r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|$)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if len(blocks) > MAX_LINES:
        raise OFXError(TOO_LONG)

    lines, repeated = [], Counter()
    for number, block in enumerate(blocks, start=1):
        try:
            day = _date(_tag(block, "DTPOSTED"))
            amount = _amount(_tag(block, "TRNAMT"))
        except (ValueError, InvalidOperation):
            raise OFXError(BAD_LINE.format(number=number)) from None
        if not amount:
            continue
        description = _description(block)
        external_id = _external_id(_tag(block, "FITID"), day, amount, description)
        repeated[external_id] += 1
        if repeated[external_id] > 1:  # linhas idênticas no mesmo arquivo
            external_id = f"{external_id}#{repeated[external_id]}"
        lines.append(Line(external_id, day, amount, description))

    if not lines:
        raise OFXError(EMPTY)
    return lines
