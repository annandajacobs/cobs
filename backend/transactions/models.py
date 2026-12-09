from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class Transaction(models.Model):
    class Type(models.TextChoices):
        INCOME = "income", "Receita"
        EXPENSE = "expense", "Despesa"
        TRANSFER = "transfer", "Transferência"

    class Status(models.TextChoices):
        PAID = "paid", "Realizada"
        PENDING = "pending", "Pendente"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    # RESTRICT impede apagar registros em uso, mas permite a exclusão em cascata
    # de todos os dados quando o próprio usuário é removido.
    account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta",
        on_delete=models.RESTRICT,
        related_name="transactions",
    )
    destination_account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta de destino",
        on_delete=models.RESTRICT,
        related_name="received_transfers",
        null=True,
        blank=True,
    )
    category = models.ForeignKey(
        "categories.Category",
        verbose_name="categoria",
        on_delete=models.RESTRICT,
        related_name="transactions",
        null=True,
        blank=True,
    )
    type = models.CharField("tipo", max_length=10, choices=Type.choices)
    description = models.CharField("descrição", max_length=200)
    amount = models.DecimalField(
        "valor",
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    transaction_date = models.DateTimeField("data")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PAID
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]
        verbose_name = "movimentação"
        verbose_name_plural = "movimentações"
        indexes = [
            models.Index(
                fields=["user", "-transaction_date"], name="transaction_user_date_idx"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="transaction_amount_must_be_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        type="transfer",
                        destination_account__isnull=False,
                        category__isnull=True,
                    )
                    | (~Q(type="transfer") & Q(destination_account__isnull=True))
                ),
                name="transaction_destination_matches_type",
            ),
            models.CheckConstraint(
                condition=(
                    Q(destination_account__isnull=True)
                    | ~Q(destination_account=F("account"))
                ),
                name="transaction_accounts_must_differ",
            ),
        ]

    def __str__(self):
        return f"{self.description} - R$ {self.amount}"

    def clean(self):
        """Consistência entre tipo, contas, categoria e dono dos registros."""
        errors = {}

        if self.account_id and self.account.user_id != self.user_id:
            errors["account"] = "Esta conta não pertence ao usuário."

        if self.type == self.Type.TRANSFER:
            if not self.destination_account_id:
                errors["destination_account"] = (
                    "Informe a conta de destino da transferência."
                )
            elif self.destination_account.user_id != self.user_id:
                errors["destination_account"] = (
                    "A conta de destino não pertence ao usuário."
                )
            elif self.destination_account_id == self.account_id:
                errors["destination_account"] = (
                    "A conta de destino deve ser diferente da conta de origem."
                )
            if self.category_id:
                errors["category"] = "Transferências não possuem categoria."
        else:
            if self.destination_account_id:
                errors["destination_account"] = (
                    "Apenas transferências podem possuir conta de destino."
                )
            if self.category_id:
                if self.category.user_id != self.user_id:
                    errors["category"] = "Esta categoria não pertence ao usuário."
                elif self.category.type != self.type:
                    errors["category"] = (
                        "A categoria não corresponde ao tipo da movimentação."
                    )

        if errors:
            raise ValidationError(errors)
