from decimal import Decimal

from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from .models import Transaction


def transactions_for(user):
    """Movimentações do usuário, com o total já estornado de cada despesa."""
    refunded = (
        Transaction.objects.filter(
            refund_of=OuterRef("pk"), status__in=Transaction.EFFECTIVE_STATUSES
        )
        .order_by()
        .values("refund_of")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return (
        Transaction.objects.filter(user=user)
        .select_related(
            "account",
            "destination_account",
            "category",
            "installment_purchase",
            "refund_of",
        )
        .annotate(
            refunded_amount=Coalesce(
                Subquery(refunded),
                Value(Decimal("0")),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            )
        )
    )


def uncategorized(user):
    """Despesas e receitas sem categoria que podem recebê-la, das mais recentes.

    Ficam de fora transferências e estornos (não têm categoria própria),
    parcelas (a categoria é a da compra parcelada) e canceladas.
    """
    return (
        Transaction.objects.filter(
            user=user,
            category__isnull=True,
            type__in=[Transaction.Type.EXPENSE, Transaction.Type.INCOME],
            installment_purchase__isnull=True,
        )
        .exclude(status=Transaction.Status.CANCELLED)
        .select_related("account")
        .order_by("-transaction_date", "-pk")
    )
