from django.db.models import Count

from .models import RecurringTransaction


def recurrences_for(user):
    return (
        RecurringTransaction.objects.filter(user=user)
        .select_related("account", "destination_account", "category")
        .annotate(occurrence_count=Count("occurrences"))
    )
