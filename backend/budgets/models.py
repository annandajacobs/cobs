from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Budget(models.Model):
    """Limite de gastos de um mês: geral (sem categoria) ou de uma categoria.

    O mês é representado pelo seu primeiro dia. O consumo não é armazenado:
    é sempre calculado a partir das movimentações (ver selectors).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="budgets"
    )
    # Sem categoria = orçamento geral do mês. Excluir a categoria remove os
    # orçamentos dela, que deixam de ter significado.
    category = models.ForeignKey(
        "categories.Category",
        verbose_name="categoria",
        on_delete=models.CASCADE,
        related_name="budgets",
        null=True,
        blank=True,
    )
    month = models.DateField("mês")
    amount = models.DecimalField(
        "limite",
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["month", "category__name"]
        verbose_name = "orçamento"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "category", "month"],
                nulls_distinct=False,  # um único orçamento geral por mês
                name="unique_budget_per_month",
                violation_error_message=(
                    "Já existe um orçamento para esta categoria neste mês."
                ),
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="budget_amount_must_be_positive"
            ),
        ]

    def __str__(self):
        target = self.category.name if self.category_id else "Geral"
        return f"{target} {self.month:%m/%Y}: R$ {self.amount}"

    def clean(self):
        errors = {}
        if self.month and self.month.day != 1:
            errors["month"] = "Informe o mês pelo seu primeiro dia."
        if self.category_id:
            if self.category.user_id != self.user_id:
                errors["category"] = "Esta categoria não pertence ao usuário."
            elif self.category.type != self.category.Type.EXPENSE:
                errors["category"] = "Orçamentos só podem usar categorias de despesa."
        if errors:
            raise ValidationError(errors)
