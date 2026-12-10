import django_filters
from django.db.models import Q

from .models import Transaction


class TransactionFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(
        field_name="transaction_date", lookup_expr="date__gte"
    )
    date_to = django_filters.DateFilter(
        field_name="transaction_date", lookup_expr="date__lte"
    )
    # Inclui transferências recebidas pela conta.
    account = django_filters.NumberFilter(method="filter_account")
    category = django_filters.NumberFilter(field_name="category_id")
    search = django_filters.CharFilter(
        field_name="description", lookup_expr="icontains"
    )
    ordering = django_filters.OrderingFilter(
        fields=["transaction_date", "amount", "created_at"]
    )

    class Meta:
        model = Transaction
        fields = ["type", "status", "recurrence", "installment_purchase"]

    def filter_account(self, queryset, name, value):
        return queryset.filter(Q(account_id=value) | Q(destination_account_id=value))
