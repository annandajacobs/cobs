from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from config import schedule
from transactions.models import Transaction


class RecurringTransaction(models.Model):
    """Regra que gera movimentações repetidas.

    A regra não é uma movimentação: não entra em saldos nem relatórios. Ela gera
    ocorrências (movimentações comuns, sempre *pendentes*, ligadas a ela por
    `recurrence` e `occurrence_date`), que o usuário confirma quando o dinheiro
    de fato se move.
    """

    class Frequency(models.TextChoices):
        DAILY = schedule.DAILY, "Diária"
        WEEKLY = schedule.WEEKLY, "Semanal"
        MONTHLY = schedule.MONTHLY, "Mensal"
        YEARLY = schedule.YEARLY, "Anual"

    class Status(models.TextChoices):
        ACTIVE = "active", "Ativa"
        PAUSED = "paused", "Pausada"
        FINISHED = "finished", "Encerrada"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recurring_transactions",
    )
    account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta",
        on_delete=models.RESTRICT,
        related_name="recurring_transactions",
    )
    destination_account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta de destino",
        on_delete=models.RESTRICT,
        related_name="recurring_transfers",
        null=True,
        blank=True,
    )
    category = models.ForeignKey(
        "categories.Category",
        verbose_name="categoria",
        on_delete=models.RESTRICT,
        related_name="recurring_transactions",
        null=True,
        blank=True,
    )
    type = models.CharField("tipo", max_length=10, choices=Transaction.USER_TYPES)
    description = models.CharField("descrição", max_length=200)
    amount = models.DecimalField(
        "valor",
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    frequency = models.CharField("frequência", max_length=10, choices=Frequency.choices)
    start_date = models.DateField("data inicial")
    end_date = models.DateField("data final", null=True, blank=True)
    # Próxima data da série ainda não gerada.
    next_occurrence = models.DateField("próxima ocorrência")
    status = models.CharField(
        "situação", max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["next_occurrence", "description"]
        verbose_name = "recorrência"
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="recurrence_amount_must_be_positive"
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="recurrence_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.description} ({self.get_frequency_display()})"

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": "A data final deve ser igual ou posterior à inicial."}
            )
