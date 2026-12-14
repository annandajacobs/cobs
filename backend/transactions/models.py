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
        # Devolução (total ou parcial) de uma despesa. Entra na conta na data
        # em que o dinheiro volta e reduz as despesas *daquele* mês, na
        # categoria da compra original. O mês da compra não é alterado.
        REFUND = "refund", "Estorno"

    # Tipos que o usuário escolhe livremente; estornos nascem de uma despesa.
    USER_TYPES = [
        (Type.INCOME.value, Type.INCOME.label),
        (Type.EXPENSE.value, Type.EXPENSE.label),
        (Type.TRANSFER.value, Type.TRANSFER.label),
    ]

    class Status(models.TextChoices):
        """Situações; só realizadas e pendentes afetam saldos e indicadores.

        - Realizada: o dinheiro já entrou ou saiu da conta.
        - Pendente: prevista (agendada, recorrente ou parcela a vencer). Entra
          apenas no saldo previsto e no valor comprometido dos orçamentos.
        - Cancelada: deixou de existir antes de acontecer. Mantida no histórico,
          inclusive para que recorrências e parcelamentos não a recriem.

        Devoluções não são uma situação: são movimentações do tipo estorno,
        para que o histórico dos meses anteriores não mude.
        """

        PAID = "paid", "Realizada"
        PENDING = "pending", "Pendente"
        CANCELLED = "cancelled", "Cancelada"

    # Situações que movimentam (ou vão movimentar) dinheiro.
    EFFECTIVE_STATUSES = (Status.PAID, Status.PENDING)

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
    refund_of = models.ForeignKey(
        "self",
        verbose_name="despesa estornada",
        on_delete=models.RESTRICT,
        related_name="refunds",
        null=True,
        blank=True,
    )

    invoice_month = models.DateField("mês da fatura", null=True, blank=True)
    # Identificador da linha do extrato importado; vazio no que foi digitado.
    external_id = models.CharField("id no extrato", max_length=160, blank=True)
    # Uma transferência aparece nos extratos das duas contas: este é o
    # identificador no extrato da conta de destino.
    destination_external_id = models.CharField(
        "id no extrato de destino", max_length=160, blank=True
    )
    # Origem automática: regra de recorrência ou compra parcelada.
    recurrence = models.ForeignKey(
        "recurrences.RecurringTransaction",
        verbose_name="recorrência",
        on_delete=models.SET_NULL,
        related_name="occurrences",
        null=True,
        blank=True,
    )
    occurrence_date = models.DateField("data da ocorrência", null=True, blank=True)
    installment_purchase = models.ForeignKey(
        "installments.InstallmentPurchase",
        verbose_name="compra parcelada",
        on_delete=models.CASCADE,
        related_name="installments",
        null=True,
        blank=True,
    )
    installment_number = models.PositiveSmallIntegerField(
        "número da parcela", null=True, blank=True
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
            ),
            models.Index(
                fields=["account", "invoice_month"], name="transaction_invoice_idx"
            ),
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
            models.CheckConstraint(
                condition=Q(type="refund", refund_of__isnull=False)
                | (~Q(type="refund") & Q(refund_of__isnull=True)),
                name="transaction_refund_matches_type",
            ),
            # Uma linha de extrato não é importada duas vezes na mesma conta.
            models.UniqueConstraint(
                fields=["account", "external_id"],
                condition=~Q(external_id=""),
                name="unique_external_id_per_account",
            ),
            models.UniqueConstraint(
                fields=["destination_account", "destination_external_id"],
                condition=~Q(destination_external_id=""),
                name="unique_external_id_per_destination",
            ),
            # Cada ocorrência de uma regra e cada parcela existem uma única vez.
            models.UniqueConstraint(
                fields=["recurrence", "occurrence_date"],
                name="unique_occurrence_per_recurrence",
            ),
            models.UniqueConstraint(
                fields=["installment_purchase", "installment_number"],
                name="unique_installment_number",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        installment_purchase__isnull=True,
                        installment_number__isnull=True,
                    )
                    | Q(
                        installment_purchase__isnull=False,
                        installment_number__isnull=False,
                    )
                ),
                name="transaction_installment_complete",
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
            # O estorno herda a categoria (de despesa) da compra original.
            category_type = (
                self.Type.EXPENSE if self.type == self.Type.REFUND else self.type
            )
            if self.category_id:
                if self.category.user_id != self.user_id:
                    errors["category"] = "Esta categoria não pertence ao usuário."
                elif self.category.type != category_type:
                    errors["category"] = (
                        "A categoria não corresponde ao tipo da movimentação."
                    )

        if self.type == self.Type.REFUND:
            original = self.refund_of
            if original is None:
                errors["refund_of"] = "Informe a despesa estornada."
            elif original.user_id != self.user_id:
                errors["refund_of"] = "Esta movimentação não pertence ao usuário."
            elif original.type != self.Type.EXPENSE:
                errors["refund_of"] = "Apenas despesas podem ser estornadas."
        elif self.refund_of_id:
            errors["refund_of"] = "Apenas estornos se referem a outra despesa."

        errors.update(self._card_errors(errors))

        if errors:
            raise ValidationError(errors)

    def _card_errors(self, existing):
        """Regras de cartão de crédito: só gasta, estorna e é pago por fatura."""
        errors = {}
        account = self.account if self.account_id else None
        destination = self.destination_account if self.destination_account_id else None
        if account is not None and account.is_card and "account" not in existing:
            if self.type == self.Type.INCOME:
                errors["type"] = (
                    "Cartões de crédito recebem despesas, estornos e pagamentos "
                    "de fatura, não receitas."
                )
            elif self.type == self.Type.TRANSFER:
                errors["account"] = (
                    "Não é possível transferir a partir de um cartão de crédito. "
                    "Use uma despesa no cartão."
                )

        if self.invoice_month is not None:
            on_card_charge = (
                self.type in (self.Type.EXPENSE, self.Type.REFUND)
                and account is not None
                and account.is_card
            )
            on_payment = (
                self.type == self.Type.TRANSFER
                and destination is not None
                and destination.is_card
            )
            if not (on_card_charge or on_payment):
                errors["invoice_month"] = (
                    "Apenas compras no cartão e pagamentos de fatura têm fatura."
                )
            elif self.invoice_month.day != 1:
                errors["invoice_month"] = "O mês da fatura deve ser o primeiro dia."
        return errors
