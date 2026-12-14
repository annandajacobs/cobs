"""Ferramentas de leitura oferecidas ao assistente.

Cada ferramenta recebe o usuário da sessão e usa apenas os selectors: o modelo
nunca informa de quem são os dados. A entrada vinda do modelo é validada como a
de qualquer cliente, e a execução acontece numa transação somente leitura, de
modo que uma falha de programação não consiga gravar nada.
"""

import json
from dataclasses import dataclass

from django.db import connection, transaction
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import serializers

from accounts import invoices
from accounts.selectors import accounts_for
from budgets.selectors import budgets_for
from categories.models import Category
from goals.selectors import goals_for
from installments.selectors import purchases_for
from recurrences.selectors import recurrences_for
from reports import selectors as reports
from reports.serializers import (
    CategoryQuerySerializer,
    MonthField,
    MonthlyQuerySerializer,
    SummaryQuerySerializer,
)
from transactions.models import Transaction
from transactions.selectors import transactions_for

MAX_RESULTS = 100


class ToolError(Exception):
    """Entrada recusada; a mensagem volta ao modelo para ele corrigir."""


@dataclass(frozen=True)
class Tool:
    name: str
    label: str  # como aparece para o usuário
    description: str
    params: type
    run: object
    properties: dict

    def definition(self):
        # Parâmetros fora de `properties` são recusados em `run`.
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {"type": "object", "properties": self.properties},
        }


def _month(value):
    return value.strftime("%Y-%m")


def _day(value):
    return timezone.localtime(value).date() if value else None


def _named(queryset, name, kind):
    """Localiza conta ou categoria pelo nome, sem diferenciar maiúsculas."""
    matches = list(queryset.filter(name__iexact=name.strip()))
    if not matches:
        names = ", ".join(sorted(queryset.values_list("name", flat=True))) or "nenhuma"
        raise ToolError(f"{kind} '{name}' não existe. Disponíveis: {names}.")
    return matches


# Ferramentas


class NoParams(serializers.Serializer):
    pass


def _summary(user, params):
    data = reports.summary(user, params.get("month"))
    month = data["month"]
    previous = reports.add_months(month, -1)
    return {**data, "month": _month(month), "previous_month": _month(previous)}


def _by_category(user, params):
    data = reports.by_category(user, params.get("month"), params["type"])
    for row in data["categories"]:
        del row["color"], row["category_id"]
    return {**data, "month": _month(data["month"])}


def _evolution(user, params):
    rows = reports.monthly_evolution(user, params["months"], params.get("until"))
    return [{**row, "month": _month(row["month"])} for row in rows]


def _accounts(user, params):
    result = []
    for account in accounts_for(user).order_by("name"):
        row = {
            "name": account.name,
            "type": account.get_type_display(),
            "institution": account.institution,
            "active": account.is_active,
        }
        if account.is_card:
            row |= {
                "debt": max(-account.projected_balance, reports.ZERO),
                "credit_limit": account.credit_limit,
                "used_limit": account.used_limit,
                "available_limit": account.available_limit,
                "closing_day": account.closing_day,
                "due_day": account.due_day,
            }
        else:
            row |= {
                "current_balance": account.current_balance,
                "projected_balance": account.projected_balance,
                "reserved_for_goals": account.reserved_balance,
                "available_balance": account.available_balance,
            }
        result.append(row)
    return result


class SearchParams(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    type = serializers.ChoiceField(choices=Transaction.Type.values, required=False)
    status = serializers.ChoiceField(choices=Transaction.Status.values, required=False)
    category = serializers.CharField(required=False, max_length=100)
    account = serializers.CharField(required=False, max_length=100)
    search = serializers.CharField(required=False, max_length=100)
    order = serializers.ChoiceField(
        choices=["newest", "oldest", "largest", "smallest"], default="newest"
    )
    limit = serializers.IntegerField(min_value=1, max_value=MAX_RESULTS, default=20)


ORDERING = {
    "newest": ["-transaction_date", "-id"],
    "oldest": ["transaction_date", "id"],
    "largest": ["-amount", "-transaction_date", "-id"],
    "smallest": ["amount", "transaction_date", "id"],
}


def _search(user, params):
    queryset = transactions_for(user)
    if "date_from" in params:
        queryset = queryset.filter(transaction_date__date__gte=params["date_from"])
    if "date_to" in params:
        queryset = queryset.filter(transaction_date__date__lte=params["date_to"])
    if "type" in params:
        queryset = queryset.filter(type=params["type"])
    if "status" in params:
        queryset = queryset.filter(status=params["status"])
    else:
        queryset = queryset.filter(status__in=Transaction.EFFECTIVE_STATUSES)
    if "category" in params:
        categories = Category.objects.filter(user=user)
        queryset = queryset.filter(
            category__in=_named(categories, params["category"], "A categoria")
        )
    if "account" in params:
        accounts = _named(accounts_for(user), params["account"], "A conta")
        ids = [account.pk for account in accounts]
        queryset = queryset.filter(account_id__in=ids) | queryset.filter(
            destination_account_id__in=ids
        )
    if "search" in params:
        queryset = queryset.filter(description__icontains=params["search"])

    # Somas feitas no banco, sobre todos os resultados e não só os listados.
    totals = {}
    ids = queryset.values("pk")
    for row in (
        Transaction.objects.filter(pk__in=ids)
        .values("status", "type")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("status", "type")
    ):
        totals.setdefault(row["status"], {})[row["type"]] = {
            "total": row["total"],
            "count": row["count"],
        }

    items = queryset.order_by(*ORDERING[params["order"]])[: params["limit"]]
    return {
        "matched": queryset.count(),
        "totals_by_status_and_type": totals,
        "transactions": [
            {
                "date": _day(item.transaction_date),
                "description": item.description,
                "type": item.type,
                "status": item.status,
                "amount": item.amount,
                "account": item.account.name,
                "destination_account": (
                    item.destination_account.name if item.destination_account else None
                ),
                "category": item.category.name if item.category else None,
            }
            for item in items
        ],
    }


def _budgets(user, params):
    month = params.get("month") or reports.current_month()
    return {
        "month": _month(month),
        "budgets": [
            {
                "category": b.category.name if b.category else "Geral (todas)",
                "limit": b.amount,
                "spent": b.spent,
                "committed_pending": b.committed,
                "available": b.available,
                "percentage": b.percentage,
                "projected_percentage": b.projected_percentage,
                "level": b.level,
                "projected_level": b.projected_level,
            }
            for b in budgets_for(user, month)
        ],
    }


def _goals(user, params):
    return [
        {
            "name": goal.name,
            "status": goal.get_status_display(),
            "account": goal.account.name if goal.account else None,
            "target_amount": goal.target_amount,
            "accumulated": goal.accumulated,
            "remaining": max(goal.target_amount - goal.accumulated, reports.ZERO),
            "target_date": goal.target_date,
        }
        for goal in goals_for(user).select_related("account")
    ]


class InvoiceParams(serializers.Serializer):
    month = MonthField(required=False)


def _invoice(data):
    return {
        "month": _month(data["month"]),
        "closing_date": data["closing_date"],
        "due_date": data["due_date"],
        "total": data["total"],
        "paid": data["paid_amount"],
        "remaining": data["remaining"],
        "status": dict(invoices.STATUSES)[data["status"]],
        "purchases": data["charges_count"],
    }


def _card_invoices(user, params):
    cards = [a for a in accounts_for(user).order_by("name") if a.is_card]
    result = []
    for card in cards:
        if "month" in params:
            rows = [invoices.invoice_of(card, params["month"])]
        else:
            rows = invoices.invoices_of(card)[:12]
        result.append({"card": card.name, "invoices": [_invoice(r) for r in rows]})
    return result


def _commitments(user, params):
    return {
        "recurrences": [
            {
                "description": r.description,
                "type": r.type,
                "amount": r.amount,
                "frequency": r.get_frequency_display(),
                "status": r.get_status_display(),
                "start_date": r.start_date,
                "end_date": r.end_date,
                "account": r.account.name,
                "category": r.category.name if r.category else None,
            }
            for r in recurrences_for(user)
        ],
        "installment_purchases": [
            {
                "description": p.description,
                "account": p.account.name,
                "total_amount": p.total_amount,
                "installments": p.installment_count,
                "paid_count": p.paid_count,
                "paid_amount": p.paid_amount,
                "pending_count": p.pending_count,
                "pending_amount": p.pending_amount,
                "next_due_date": _day(p.next_due_date),
            }
            for p in purchases_for(user)
        ],
    }


MONTH = {"type": "string", "description": "Mês AAAA-MM. Padrão: mês atual."}
DATE = {"type": "string", "description": "Data AAAA-MM-DD (inclusive)."}

TOOLS = [
    Tool(
        "get_summary",
        "resumo do mês",
        "Saldos das contas e totais de receitas, despesas (líquidas de estornos) e "
        "pendências de um mês, com os do mês anterior para comparação.",
        SummaryQuerySerializer,
        _summary,
        {"month": MONTH},
    ),
    Tool(
        "get_spending_by_category",
        "gastos por categoria",
        "Totais realizados de um mês por categoria, do maior para o menor.",
        CategoryQuerySerializer,
        _by_category,
        {"month": MONTH, "type": {"type": "string", "enum": ["expense", "income"]}},
    ),
    Tool(
        "get_monthly_evolution",
        "evolução mensal",
        "Receitas, despesas e resultado realizados mês a mês. Use para tendências "
        "e comparações entre vários meses.",
        MonthlyQuerySerializer,
        _evolution,
        {
            "months": {"type": "integer", "description": "1 a 24. Padrão: 6."},
            "until": {"type": "string", "description": "Último mês, AAAA-MM."},
        },
    ),
    Tool(
        "list_accounts",
        "contas e cartões",
        "Contas com saldo atual, previsto, reservado e livre; cartões com dívida, "
        "limite usado e disponível.",
        NoParams,
        _accounts,
        {},
    ),
    Tool(
        "search_transactions",
        "movimentações",
        "Procura movimentações e devolve os totais de tudo o que foi encontrado, "
        "separados por situação e tipo, além de uma amostra ordenada. Para somas, "
        "use os totais devolvidos. Sem 'status', traz realizadas e pendentes.",
        SearchParams,
        _search,
        {
            "date_from": DATE,
            "date_to": DATE,
            "type": {"type": "string", "enum": Transaction.Type.values},
            "status": {"type": "string", "enum": Transaction.Status.values},
            "category": {"type": "string", "description": "Nome da categoria."},
            "account": {"type": "string", "description": "Nome da conta ou cartão."},
            "search": {"type": "string", "description": "Trecho da descrição."},
            "order": {
                "type": "string",
                "enum": ["newest", "oldest", "largest", "smallest"],
            },
            "limit": {"type": "integer", "description": "1 a 100. Padrão: 20."},
        },
    ),
    Tool(
        "get_budgets",
        "orçamentos",
        "Orçamentos de um mês com limite, gasto, comprometido e situação.",
        SummaryQuerySerializer,
        _budgets,
        {"month": MONTH},
    ),
    Tool(
        "get_goals",
        "metas",
        "Metas com valor desejado, acumulado, quanto falta e data prevista.",
        NoParams,
        _goals,
        {},
    ),
    Tool(
        "get_card_invoices",
        "faturas",
        "Faturas dos cartões de crédito: total, pago, restante, vencimento e "
        "situação. O mês da fatura é o mês em que ela fecha.",
        InvoiceParams,
        _card_invoices,
        {"month": {"type": "string", "description": "Mês de fechamento AAAA-MM."}},
    ),
    Tool(
        "get_commitments",
        "recorrências e parcelamentos",
        "Regras recorrentes e compras parceladas, com parcelas pagas e a vencer.",
        NoParams,
        _commitments,
        {},
    ),
]
BY_NAME = {tool.name: tool for tool in TOOLS}


def definitions():
    return [tool.definition() for tool in TOOLS]


def run(user, name, arguments):
    """Executa uma ferramenta para o usuário e devolve o resultado em JSON."""
    tool = BY_NAME.get(name)
    if tool is None:
        raise ToolError(f"Ferramenta desconhecida: {name}.")
    if not isinstance(arguments, dict):
        raise ToolError("Os argumentos devem ser um objeto.")
    # Um parâmetro ignorado faria o modelo achar que o filtro foi aplicado.
    unknown = sorted(set(arguments) - set(tool.properties))
    if unknown:
        raise ToolError(f"Parâmetros desconhecidos: {', '.join(unknown)}.")
    params = tool.params(data=arguments)
    if not params.is_valid():
        raise ToolError(json.dumps(params.errors, ensure_ascii=False, default=str))

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL transaction_read_only = on")
        result = tool.run(user, params.validated_data)
        encoded = json.dumps(result, ensure_ascii=False, default=str)
        # Desfaz o ponto de salvamento, o que também encerra o modo leitura.
        transaction.set_rollback(True)
    return encoded
