"""Regras de escrita de categorias, independentes da camada HTTP."""

from django.core.exceptions import ValidationError

from config import integrity

from .models import Category

IN_USE = "Categorias com movimentações não podem ser excluídas. Desative a categoria."


def create_category(*, user, **data):
    category = Category(user=user, **data)
    category.full_clean()
    return integrity.save(category, validate=category.full_clean)


def update_category(*, category, **changes):
    new_type = changes.get("type", category.type)
    if new_type != category.type and category.transactions.exists():
        raise ValidationError(
            {"type": "Não é possível alterar o tipo de uma categoria já utilizada."}
        )
    for field, value in changes.items():
        setattr(category, field, value)
    category.full_clean()
    return integrity.save(category, validate=category.full_clean)


def delete_category(*, category):
    if category.transactions.exists():
        raise ValidationError(IN_USE)
    integrity.delete(category, in_use_message=IN_USE)
