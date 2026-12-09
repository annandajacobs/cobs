from .models import Transaction


def transactions_for(user):
    return Transaction.objects.filter(user=user).select_related(
        "account", "destination_account", "category"
    )
