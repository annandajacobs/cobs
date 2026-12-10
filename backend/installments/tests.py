from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase
from django.urls import reverse

from config import schedule
from config.testing import FinanceTestCase
from transactions.models import Transaction

from .models import InstallmentPurchase

URL = reverse("installment-list-create")


class SplitAmountTests(SimpleTestCase):
    def test_distributes_remaining_cents_to_first_installments(self):
        for total, parts, expected in (
            ("100.00", 3, ["33.34", "33.33", "33.33"]),
            ("10.00", 4, ["2.50", "2.50", "2.50", "2.50"]),
            ("0.05", 3, ["0.02", "0.02", "0.01"]),
            ("1000.01", 6, ["166.67"] + ["166.67"] + ["166.67"] * 3 + ["166.66"]),
        ):
            amounts = schedule.split_amount(Decimal(total), parts)
            self.assertEqual([str(a) for a in amounts], expected)
            self.assertEqual(sum(amounts), Decimal(total))


class InstallmentTests(FinanceTestCase):
    def create(self, **data):
        payload = {
            "account": self.checking.pk,
            "category": self.food.pk,
            "description": "Geladeira",
            "total_amount": "1000.00",
            "installment_count": 3,
            "first_due_date": "2026-01-31",
            **data,
        }
        return self.client.post(URL, payload)

    def installments(self, purchase_id):
        return Transaction.objects.filter(installment_purchase_id=purchase_id).order_by(
            "installment_number"
        )

    def balances(self):
        row = self.client.get(reverse("account-detail", args=[self.checking.pk])).data
        return row["current_balance"], row["projected_balance"]

    def test_creates_pending_installments(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        purchase = response.data
        self.assertEqual((purchase["pending_count"], purchase["paid_count"]), (3, 0))
        self.assertEqual(purchase["pending_amount"], "1000.00")
        self.assertEqual(purchase["installment_amount"], "333.33")

        rows = [
            (t.description, str(t.amount), t.transaction_date.date(), t.status)
            for t in self.installments(purchase["id"])
        ]
        self.assertEqual(
            rows,
            [
                ("Geladeira (1/3)", "333.34", date(2026, 1, 31), "pending"),
                ("Geladeira (2/3)", "333.33", date(2026, 2, 28), "pending"),
                ("Geladeira (3/3)", "333.33", date(2026, 3, 31), "pending"),
            ],
        )

    def test_total_never_counts_only_installments(self):
        purchase = self.create().data
        self.assertEqual(self.balances(), ("1000.00", "0.00"))

        first = self.installments(purchase["id"]).first()
        self.client.patch(
            reverse("transaction-detail", args=[first.pk]), {"status": "paid"}
        )
        self.assertEqual(self.balances(), ("666.66", "0.00"))

        # O orçamento de janeiro recebe só a parcela de janeiro.
        self.client.post(
            reverse("budget-list-create"),
            {"category": self.food.pk, "month": "2026-01", "amount": "500.00"},
        )
        budget = self.client.get(reverse("budget-list-create"), {"month": "2026-01"})
        self.assertEqual(budget.data[0]["spent"], "333.34")

        detail = self.client.get(reverse("installment-detail", args=[purchase["id"]]))
        self.assertEqual(
            (detail.data["paid_count"], detail.data["pending_count"]), (1, 2)
        )
        self.assertEqual(detail.data["paid_amount"], "333.34")
        self.assertEqual(len(detail.data["installments"]), 3)
        self.assertEqual(detail.data["next_due_date"][:10], "2026-02-28")

    def test_installment_amount_and_type_are_locked(self):
        purchase = self.create().data
        installment = self.installments(purchase["id"]).first()
        url = reverse("transaction-detail", args=[installment.pk])
        self.assertEqual(self.client.patch(url, {"amount": "1.00"}).status_code, 400)
        self.assertEqual(self.client.patch(url, {"type": "income"}).status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 400)
        response = self.client.patch(
            url, {"transaction_date": "2026-02-05T12:00:00-03:00"}
        )
        self.assertEqual(response.status_code, 200)

    def test_cancel_keeps_paid_installments(self):
        purchase = self.create().data
        first = self.installments(purchase["id"]).first()
        self.client.patch(
            reverse("transaction-detail", args=[first.pk]), {"status": "paid"}
        )

        url = reverse("installment-cancel", args=[purchase["id"]])
        self.assertEqual(self.client.post(url).data, {"cancelled": 2})
        self.assertEqual(
            list(self.installments(purchase["id"]).values_list("status", flat=True)),
            ["paid", "cancelled", "cancelled"],
        )
        # Com parcela paga, a compra não pode ser excluída.
        detail = reverse("installment-detail", args=[purchase["id"]])
        self.assertEqual(self.client.delete(detail).status_code, 400)

    def test_delete_without_payments_removes_installments(self):
        purchase = self.create().data
        detail = reverse("installment-detail", args=[purchase["id"]])
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_validation(self):
        for data, field in (
            ({"installment_count": 1}, "installment_count"),
            ({"installment_count": 361}, "installment_count"),
            ({"total_amount": "0.02", "installment_count": 3}, "total_amount"),
            ({"category": self.salary.pk}, "category"),
            ({"account": self.other_account.pk}, "account"),
        ):
            response = self.create(**data)
            self.assertEqual(response.status_code, 400, data)
            self.assertIn(field, response.data, data)
        self.assertEqual(InstallmentPurchase.objects.count(), 0)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_isolated_per_user(self):
        purchase = self.create().data
        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(URL).data["count"], 0)
        for name in ("installment-detail", "installment-cancel"):
            url = reverse(name, args=[purchase["id"]])
            response = (
                self.client.post(url)
                if name.endswith("cancel")
                else self.client.get(url)
            )
            self.assertEqual(response.status_code, 404)
