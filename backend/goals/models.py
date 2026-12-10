from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class Goal(models.Model):
    """Objetivo financeiro.

    O valor acumulado é uma *reserva* do saldo de uma conta do usuário (onde o
    dinheiro fica guardado). Aportes não criam movimentações nem alteram
    saldos, então o patrimônio nunca é contado duas vezes; mas só podem usar o
    saldo *livre* da conta (o que ainda não está reservado para outras metas).
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Em andamento"
        ACHIEVED = "achieved", "Concluída"
        CANCELLED = "cancelled", "Cancelada"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="goals"
    )
    name = models.CharField("nome", max_length=100)
    # Opcional só para metas antigas; novas metas exigem a conta (services).
    account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta",
        on_delete=models.RESTRICT,
        related_name="goals",
        null=True,
        blank=True,
    )
    target_amount = models.DecimalField(
        "valor desejado",
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    target_date = models.DateField("data prevista", null=True, blank=True)
    status = models.CharField(
        "situação", max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "target_date", "name"]
        verbose_name = "meta"
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                name="unique_goal_name_per_user",
                violation_error_message="Você já possui uma meta com este nome.",
            ),
            models.CheckConstraint(
                condition=Q(target_amount__gt=0),
                name="goal_target_must_be_positive",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if self.account_id and self.account.user_id != self.user_id:
            raise ValidationError({"account": "Esta conta não pertence ao usuário."})


class GoalContribution(models.Model):
    """Aporte (valor positivo) ou resgate (valor negativo) de uma meta."""

    goal = models.ForeignKey(
        Goal, on_delete=models.CASCADE, related_name="contributions"
    )
    amount = models.DecimalField("valor", max_digits=14, decimal_places=2)
    date = models.DateField("data")
    note = models.CharField("observação", max_length=200, blank=True)
    # Movimentação que originou o aporte (ex.: transferência para a poupança).
    # É apenas rastreabilidade: cada movimentação comprova um único aporte.
    transaction = models.OneToOneField(
        "transactions.Transaction",
        verbose_name="movimentação",
        on_delete=models.SET_NULL,
        related_name="goal_contribution",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "aporte"
        constraints = [
            models.CheckConstraint(
                condition=~Q(amount=0), name="contribution_amount_not_zero"
            ),
        ]

    def __str__(self):
        return f"{self.goal}: R$ {self.amount}"

    def clean(self):
        if self.amount == 0:
            raise ValidationError({"amount": "Informe um valor diferente de zero."})
