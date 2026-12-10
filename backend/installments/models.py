from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class InstallmentPurchase(models.Model):
    """Compra parcelada: identifica a compra original.

    O valor total *não* é uma movimentação. Cada parcela é uma despesa comum
    (ligada por `installment_purchase`), pendente até ser paga, com a data do
    seu vencimento. Assim saldos, relatórios e orçamentos contam cada parcela
    uma única vez, no mês em que ela é paga, e nunca o total da compra.
    """

    MAX_INSTALLMENTS = 360

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="installment_purchases",
    )
    account = models.ForeignKey(
        "accounts.Account",
        verbose_name="conta",
        on_delete=models.RESTRICT,
        related_name="installment_purchases",
    )
    category = models.ForeignKey(
        "categories.Category",
        verbose_name="categoria",
        on_delete=models.RESTRICT,
        related_name="installment_purchases",
        null=True,
        blank=True,
    )
    description = models.CharField("descrição", max_length=180)
    total_amount = models.DecimalField(
        "valor total",
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.02"))],
    )
    installment_count = models.PositiveSmallIntegerField(
        "quantidade de parcelas",
        validators=[MinValueValidator(2), MaxValueValidator(MAX_INSTALLMENTS)],
    )
    first_due_date = models.DateField("vencimento da primeira parcela")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-first_due_date", "-created_at"]
        verbose_name = "compra parcelada"
        verbose_name_plural = "compras parceladas"
        constraints = [
            models.CheckConstraint(
                condition=Q(installment_count__gte=2) & Q(installment_count__lte=360),
                name="installment_count_range",
            ),
            # Cada parcela precisa de pelo menos R$ 0,01.
            models.CheckConstraint(
                condition=Q(
                    total_amount__gte=models.F("installment_count") * Decimal("0.01")
                ),
                name="installment_total_covers_count",
            ),
        ]

    def __str__(self):
        return f"{self.description} ({self.installment_count}x)"
