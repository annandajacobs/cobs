from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower

hex_color = RegexValidator(r"^#[0-9a-fA-F]{6}\Z", "Informe uma cor no formato #RRGGBB.")


class Category(models.Model):
    class Type(models.TextChoices):
        INCOME = "income", "Receita"
        EXPENSE = "expense", "Despesa"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="categories"
    )
    name = models.CharField("nome", max_length=80)
    type = models.CharField("tipo", max_length=10, choices=Type.choices)
    color = models.CharField(
        "cor", max_length=7, default="#64748b", validators=[hex_color]
    )
    is_active = models.BooleanField("ativa", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "categoria"
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                "type",
                name="unique_category_per_user",
                violation_error_message=(
                    "Você já possui uma categoria com este nome e tipo."
                ),
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.get_type_display()})"
