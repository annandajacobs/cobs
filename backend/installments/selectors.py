from decimal import Decimal

from django.db.models import Count, DecimalField, Min, Q, Sum, Value
from django.db.models.functions import Coalesce

from transactions.models import Transaction

from .models import InstallmentPurchase

MONEY = DecimalField(max_digits=16, decimal_places=2)
Status = Transaction.Status


def _sum(status):
    return Coalesce(
        Sum("installments__amount", filter=Q(installments__status=status)),
        Value(Decimal("0")),
        output_field=MONEY,
    )


def purchases_for(user):
    """Compras com o acompanhamento de parcelas pagas e pendentes."""
    return (
        InstallmentPurchase.objects.filter(user=user)
        .select_related("account", "category")
        .annotate(
            paid_count=Count(
                "installments", filter=Q(installments__status=Status.PAID)
            ),
            pending_count=Count(
                "installments", filter=Q(installments__status=Status.PENDING)
            ),
            cancelled_count=Count(
                "installments",
                filter=Q(installments__status=Status.CANCELLED),
            ),
            paid_amount=_sum(Status.PAID),
            pending_amount=_sum(Status.PENDING),
            next_due_date=Min(
                "installments__transaction_date",
                filter=Q(installments__status=Status.PENDING),
            ),
        )
    )


def installments_of(purchase):
    return purchase.installments.select_related("account", "category").order_by(
        "installment_number"
    )
