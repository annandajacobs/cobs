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


# Cores das categorias criadas automaticamente, em ordem.
NEW_CATEGORY_COLORS = [
    "#2563eb",
    "#16a34a",
    "#db2777",
    "#ea580c",
    "#7c3aed",
    "#0891b2",
    "#ca8a04",
    "#dc2626",
]


def category_named(*, user, name, type):
    """A categoria do usuário com esse nome e tipo, criada se ainda não existe.

    O nome não se repete por tipo (ignorando maiúsculas), então pedidos
    seguidos com o mesmo nome reaproveitam a mesma categoria. Uma categoria
    inativa é devolvida como está: quem a usa recusa com a mensagem de sempre.
    """
    existing = Category.objects.filter(user=user, type=type, name__iexact=name).first()
    if existing is not None:
        return existing
    count = Category.objects.filter(user=user).count()
    return create_category(
        user=user,
        name=name,
        type=type,
        color=NEW_CATEGORY_COLORS[count % len(NEW_CATEGORY_COLORS)],
    )
