from datetime import date
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase
from django.urls import reverse

from config import schedule
from config.testing import FinanceTestCase
from transactions.models import Transaction

from .models import RecurringTransaction

URL = reverse("recurrence-list-create")
TODAY = date(2026, 3, 15)


class ScheduleTests(SimpleTestCase):
    def test_monthly_keeps_anchor_day(self):
        start = date(2026, 1, 31)
        self.assertEqual(
            [schedule.nth_occurrence(start, "monthly", n) for n in range(4)],
            [
                date(2026, 1, 31),
                date(2026, 2, 28),
                date(2026, 3, 31),
                date(2026, 4, 30),
            ],
        )
        self.assertEqual(
            schedule.nth_occurrence(date(2024, 2, 29), "yearly", 1), date(2025, 2, 28)
        )

    def test_first_occurrence_from(self):
        for frequency, start, earliest, expected in (
            ("daily", date(2026, 1, 1), date(2026, 3, 15), date(2026, 3, 15)),
            ("weekly", date(2026, 1, 1), date(2026, 3, 15), date(2026, 3, 19)),
            ("monthly", date(2026, 1, 31), date(2026, 3, 1), date(2026, 3, 31)),
            ("monthly", date(2026, 1, 10), date(2026, 3, 11), date(2026, 4, 10)),
            ("yearly", date(2025, 6, 1), date(2026, 3, 15), date(2026, 6, 1)),
            ("monthly", date(2026, 5, 1), date(2026, 3, 1), date(2026, 5, 1)),
        ):
            self.assertEqual(
                schedule.first_occurrence_from(start, frequency, earliest),
                expected,
                frequency,
            )


@mock.patch("django.utils.timezone.localdate", return_value=TODAY)
class RecurrenceTests(FinanceTestCase):
    def create(self, **data):
        payload = {
            "account": self.checking.pk,
            "category": self.food.pk,
            "type": "expense",
            "description": "Academia",
            "amount": "99.90",
            "frequency": "monthly",
            "start_date": "2026-02-10",
            **data,
        }
        return self.client.post(URL, payload)

    def occurrences(self, rule_id):
        return list(
            Transaction.objects.filter(recurrence_id=rule_id)
            .order_by("occurrence_date")
            .values_list("occurrence_date", "status")
        )

    def generate(self):
        return self.client.post(reverse("recurrence-generate")).data

    def test_generates_pending_occurrences_up_to_horizon(self, _):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        rule = response.data
        # Horizonte: 15/03 + 30 dias = 14/04. Nada é marcado como pago.
        self.assertEqual(
            self.occurrences(rule["id"]),
            [
                (date(2026, 2, 10), "pending"),
                (date(2026, 3, 10), "pending"),
                (date(2026, 4, 10), "pending"),
            ],
        )
        self.assertEqual(rule["next_occurrence"], "2026-05-10")
        self.assertEqual(rule["occurrence_count"], 3)
        self.assertEqual(rule["status"], "active")

        occurrence = Transaction.objects.get(occurrence_date=date(2026, 3, 10))
        self.assertEqual(
            (occurrence.description, occurrence.amount, occurrence.category),
            ("Academia", occurrence.amount, self.food),
        )
        history = self.client.get(
            reverse("transaction-list-create"), {"recurrence": rule["id"]}
        )
        self.assertEqual(history.data["count"], 3)

    def test_generation_is_idempotent(self, localdate):
        rule = self.create().data
        self.assertEqual(self.generate()["created"], 0)
        call_command("generate_recurrences", stdout=mock.Mock())
        self.assertEqual(len(self.occurrences(rule["id"])), 3)

        # Ocorrências excluídas ou canceladas não são recriadas.
        Transaction.objects.filter(occurrence_date=date(2026, 4, 10)).delete()
        self.assertEqual(self.generate()["created"], 0)

        localdate.return_value = date(2026, 4, 20)
        self.assertEqual(self.generate()["created"], 1)  # 10/05
        self.assertEqual(self.generate()["created"], 0)

    def test_pause_and_resume_skip_missed_dates(self, localdate):
        rule = self.create().data
        url = reverse("recurrence-pause", args=[rule["id"]])
        self.assertEqual(self.client.post(url).data["status"], "paused")
        self.assertEqual(self.client.post(url).status_code, 400)

        localdate.return_value = date(2026, 7, 1)
        self.assertEqual(self.generate()["created"], 0)

        resumed = self.client.post(reverse("recurrence-resume", args=[rule["id"]]))
        self.assertEqual(resumed.data["status"], "active")
        dates = [day for day, _ in self.occurrences(rule["id"])]
        # Maio e junho caíram durante a pausa e foram pulados.
        self.assertEqual(dates[-1], date(2026, 7, 10))
        self.assertNotIn(date(2026, 5, 10), dates)
        self.assertNotIn(date(2026, 6, 10), dates)

    def test_end_date_finishes_the_rule(self, _):
        rule = self.create(
            frequency="weekly", start_date="2026-03-01", end_date="2026-03-20"
        ).data
        self.assertEqual(
            [day for day, _ in self.occurrences(rule["id"])],
            [date(2026, 3, 1), date(2026, 3, 8), date(2026, 3, 15)],
        )
        self.assertEqual(rule["status"], "finished")

        url = reverse("recurrence-detail", args=[rule["id"]])
        extended = self.client.patch(url, {"end_date": "2026-03-31"}).data
        self.assertEqual(
            (extended["status"], extended["occurrence_count"]), ("finished", 5)
        )

        # Sem data final, volta a ficar ativa e gera até o horizonte (14/04).
        open_ended = self.client.patch(url, {"end_date": None}).data
        self.assertEqual(
            (open_ended["status"], open_ended["occurrence_count"]), ("active", 7)
        )

    def test_editing_affects_only_future_occurrences(self, localdate):
        rule = self.create().data
        url = reverse("recurrence-detail", args=[rule["id"]])
        response = self.client.patch(url, {"amount": "120.00", "frequency": "daily"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["frequency"], "monthly")  # imutável
        localdate.return_value = date(2026, 4, 20)
        self.generate()
        amounts = list(
            Transaction.objects.filter(recurrence_id=rule["id"])
            .order_by("occurrence_date")
            .values_list("amount", flat=True)
        )
        self.assertEqual(
            [str(a) for a in amounts], ["99.90", "99.90", "99.90", "120.00"]
        )

    def test_delete_keeps_past_and_removes_future_pending(self, _):
        rule = self.create().data
        Transaction.objects.filter(occurrence_date=date(2026, 2, 10)).update(
            status="paid"
        )
        self.client.delete(reverse("recurrence-detail", args=[rule["id"]]))
        remaining = Transaction.objects.order_by("occurrence_date")
        self.assertEqual(
            list(remaining.values_list("occurrence_date", "recurrence")),
            [(date(2026, 2, 10), None), (date(2026, 3, 10), None)],
        )

    def test_validates_like_a_transaction(self, _):
        for data, field in (
            ({"type": "transfer", "category": None}, "destination_account"),
            ({"category": self.salary.pk}, "category"),
            ({"account": self.other_account.pk}, "account"),
            ({"amount": "0"}, "amount"),
            ({"end_date": "2026-01-01"}, "end_date"),
            ({"start_date": "2024-01-01"}, "start_date"),
            ({"frequency": "hourly"}, "frequency"),
        ):
            response = self.create(**data)
            self.assertEqual(response.status_code, 400, data)
            self.assertIn(field, response.data, data)
        self.assertEqual(RecurringTransaction.objects.count(), 0)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_invalid_rule_does_not_block_the_others(self, localdate):
        broken = self.create().data
        self.create(description="Aluguel")
        old = self.checking.__class__.objects.create(
            user=self.user, name="Antiga", type="cash", is_active=False
        )
        RecurringTransaction.objects.filter(pk=broken["id"]).update(account=old)

        localdate.return_value = date(2026, 4, 20)
        result = self.generate()
        self.assertEqual(result["created"], 1)
        self.assertEqual([f["id"] for f in result["failed"]], [broken["id"]])
        # A regra com erro não avança: será tentada de novo.
        rule = RecurringTransaction.objects.get(pk=broken["id"])
        self.assertEqual(rule.next_occurrence, date(2026, 5, 10))

    def test_isolated_per_user(self, _):
        foreign = RecurringTransaction.objects.create(
            user=self.other_user,
            account=self.other_account,
            type="expense",
            description="Alheia",
            amount="1.00",
            frequency="monthly",
            start_date=TODAY,
            next_occurrence=TODAY,
        )
        self.assertEqual(self.client.get(URL).data, [])
        detail = reverse("recurrence-detail", args=[foreign.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        pause = reverse("recurrence-pause", args=[foreign.pk])
        self.assertEqual(self.client.post(pause).status_code, 404)
        self.assertEqual(self.generate()["created"], 0)
        self.assertEqual(Transaction.objects.count(), 0)
