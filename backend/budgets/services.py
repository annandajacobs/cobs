"""Regras de escrita de orçamentos, independentes da camada HTTP."""

from django.core.exceptions import ValidationError

from config import integrity
from reports.selectors import add_months

from .models import Budget


def _check_category(budget):
    if budget.category_id and not budget.category.is_active:
        raise ValidationError(
            {"category": "Não é possível utilizar uma categoria inativa."}
        )


def create_budget(*, user, **data):
    budget = Budget(user=user, **data)
    budget.full_clean()
    _check_category(budget)
    return integrity.save(budget, validate=budget.full_clean)


def update_budget(*, budget, amount):
    """Só o limite muda; categoria e mês identificam o orçamento."""
    budget.amount = amount
    budget.full_clean()
    return integrity.save(budget, validate=budget.full_clean)


def delete_budget(*, budget):
    budget.delete()


def copy_budgets(*, user, month):
    """Copia para `month` os orçamentos do mês anterior que ainda não existem.

    Categorias inativas são ignoradas. Repetir a cópia, ou executá-la em
    paralelo, não duplica nada: a constraint única descarta os já existentes.
    """
    existing = set(
        Budget.objects.filter(user=user, month=month).values_list(
            "category_id", flat=True
        )
    )
    previous = Budget.objects.filter(user=user, month=add_months(month, -1)).exclude(
        category__is_active=False
    )
    if not previous.exists():
        raise ValidationError("Não há orçamentos no mês anterior para copiar.")
    missing = [
        Budget(user=user, category_id=b.category_id, month=month, amount=b.amount)
        for b in previous
        if b.category_id not in existing
    ]
    Budget.objects.bulk_create(missing, ignore_conflicts=True)
    return len(missing)
