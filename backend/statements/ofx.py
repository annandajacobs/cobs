"""Leitura de extratos OFX de conta e de cartão. Sem acesso ao banco.

O OFX 1.x é SGML (as tags de valor não são fechadas) e o 2.x é XML; a leitura
por blocos `<STMTTRN>` atende os dois sem um interpretador de XML, o que também
evita os riscos de entidades externas em arquivos enviados pelo usuário.
"""

import html
import re
from datetime import date
from decimal import InvalidOperation

from . import common

NOT_OFX = "O arquivo não parece ser um extrato OFX."
MANY_ACCOUNTS = "O arquivo tem mais de uma conta. Exporte uma conta por vez."


def is_ofx(content):
    return b"<OFX>" in content.upper()


def is_card(content):
    """Extrato de cartão de crédito (fatura)."""
    return b"<CCSTMTRS>" in content.upper()


def _tag(block, name):
    match = re.search(rf"<{name}>([^<\r\n]*)", block, re.IGNORECASE)
    return html.unescape(match[1]).strip() if match else ""


def _date(value):
    # AAAAMMDD, opcionalmente seguido de hora e fuso; vale o dia do extrato.
    if not re.match(r"\d{8}", value):
        raise ValueError
    return date(int(value[:4]), int(value[4:6]), int(value[6:8]))


def _description(block):
    name, memo = _tag(block, "NAME"), _tag(block, "MEMO")
    if name and memo and name.lower() not in memo.lower():
        return common.clean_description(f"{name} - {memo}")
    return common.clean_description(memo or name)


def parse(content):
    """Lançamentos do extrato, na ordem do arquivo."""
    if not is_ofx(content):
        raise common.ParseError(NOT_OFX)
    text = common.decode(content)
    upper = text.upper()
    if upper.count("<STMTRS>") + upper.count("<CCSTMTRS>") > 1:
        raise common.ParseError(MANY_ACCOUNTS)

    # Cada bloco termina no fechamento, no próximo lançamento ou no fim da lista.
    blocks = re.findall(
        r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|$)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    entries = []
    for number, block in enumerate(blocks, start=1):
        try:
            day = _date(_tag(block, "DTPOSTED"))
            amount = common.parse_amount(_tag(block, "TRNAMT"))
        except (ValueError, InvalidOperation):
            raise common.ParseError(common.BAD_LINE.format(number=number)) from None
        entries.append((_tag(block, "FITID"), day, amount, _description(block)))
    return common.build_lines(entries)
