from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Account(models.Model):
    class Type(models.TextChoices):
        CHECKING = "checking", "Conta corrente"
        SAVINGS = "savings", "Poupança"
        CASH = "cash", "Dinheiro físico"
        DIGITAL = "digital", "Carteira digital"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accounts"
    )
    name = models.CharField("nome", max_length=100)
    type = models.CharField("tipo", max_length=20, choices=Type.choices)
    institution = models.CharField("instituição", max_length=100, blank=True)
    initial_balance = models.DecimalField(
        "saldo inicial", max_digits=14, decimal_places=2, default=0
    )
    is_active = models.BooleanField("ativa", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                name="unique_account_name_per_user",
                violation_error_message="Você já possui uma conta com este nome.",
            )
        ]

    def __str__(self):
        return self.name
