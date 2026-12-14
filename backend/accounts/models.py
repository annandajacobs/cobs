from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class Account(models.Model):
    class Type(models.TextChoices):
        CHECKING = "checking", "Conta corrente"
        SAVINGS = "savings", "Poupança"
        CASH = "cash", "Dinheiro físico"
        DIGITAL = "digital", "Carteira digital"
        CREDIT_CARD = "credit_card", "Cartão de crédito"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accounts"
    )
    name = models.CharField("nome", max_length=100)
    type = models.CharField("tipo", max_length=20, choices=Type.choices)
    institution = models.CharField("instituição", max_length=100, blank=True)
    initial_balance = models.DecimalField(
        "saldo inicial", max_digits=14, decimal_places=2, default=0
    )
    # Apenas cartões de crédito: limite e dias (1 a 28, existentes em todo mês).
    credit_limit = models.DecimalField(
        "limite",
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    closing_day = models.PositiveSmallIntegerField(
        "dia de fechamento",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(28)],
    )
    due_day = models.PositiveSmallIntegerField(
        "dia de vencimento",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(28)],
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
            ),
            # Cartão tem limite, fechamento e vencimento; as demais contas não.
            models.CheckConstraint(
                condition=(
                    Q(
                        type="credit_card",
                        credit_limit__gt=0,
                        closing_day__gte=1,
                        closing_day__lte=28,
                        due_day__gte=1,
                        due_day__lte=28,
                    )
                    | Q(
                        ~Q(type="credit_card"),
                        credit_limit__isnull=True,
                        closing_day__isnull=True,
                        due_day__isnull=True,
                    )
                ),
                name="account_card_fields",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_card(self):
        return self.type == self.Type.CREDIT_CARD

    def clean(self):
        card_fields = {
            "credit_limit": "o limite",
            "closing_day": "o dia de fechamento",
            "due_day": "o dia de vencimento",
        }
        errors = {}
        for field, label in card_fields.items():
            value = getattr(self, field)
            if self.is_card and value is None:
                errors[field] = f"Informe {label} do cartão."
            elif not self.is_card and value is not None:
                errors[field] = "Apenas cartões de crédito possuem este campo."
        if errors:
            raise ValidationError(errors)
