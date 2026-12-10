"""Gera as ocorrências devidas de todos os usuários (para agendar no cron)."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from recurrences.models import RecurringTransaction
from recurrences.services import generate_for_user


class Command(BaseCommand):
    help = "Gera as ocorrências pendentes das recorrências ativas."

    def handle(self, *args, **options):
        users = (
            get_user_model()
            .objects.filter(
                recurring_transactions__status=RecurringTransaction.Status.ACTIVE
            )
            .distinct()
        )
        created = failed = 0
        for user in users:
            result = generate_for_user(user)
            created += result["created"]
            failed += len(result["failed"])
        self.stdout.write(
            f"{created} ocorrência(s) gerada(s); {failed} regra(s) com erro."
        )
