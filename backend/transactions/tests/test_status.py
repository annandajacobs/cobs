from django.urls import reverse

from config.testing import FinanceTestCase, local
from transactions.models import Transaction


class TransactionStatusTests(FinanceTestCase):
    def patch(self, transaction, **data):
        return self.client.patch(
            reverse("transaction-detail", args=[transaction.pk]), data
        )

    def balances(self):
        return {
            row["name"]: (row["current_balance"], row["projected_balance"])
            for row in self.client.get(reverse("account-list-create")).data
        }

    def test_transitions(self):
        pending = self.transaction("expense", "10.00", status="pending")
        paid = self.transaction("expense", "10.00")

        # Realizadas não são canceladas: desfazem-se com um estorno.
        response = self.patch(paid, status="cancelled")
        self.assertEqual(response.status_code, 400)
        self.assertIn("estorno", response.data["status"][0])
        self.assertEqual(self.patch(paid, status="refunded").status_code, 400)

        self.assertEqual(self.patch(pending, status="cancelled").status_code, 200)
        self.assertEqual(self.patch(pending, status="paid").status_code, 400)
        self.assertEqual(self.patch(pending, status="pending").status_code, 200)
        self.assertEqual(self.patch(paid, status="pending").status_code, 200)

    def test_new_transactions_must_be_paid_or_pending(self):
        for data in ({"status": "cancelled"}, {"type": "refund"}):
            response = self.client.post(
                reverse("transaction-list-create"),
                {
                    "account": self.checking.pk,
                    "type": "expense",
                    "description": "x",
                    "amount": "1.00",
                    "transaction_date": "2026-03-10T12:00:00-03:00",
                    **data,
                },
            )
            self.assertEqual(response.status_code, 400, data)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_cancelled_do_not_affect_balances_or_reports(self):
        cancelled = self.transaction("expense", "100.00", status="pending")
        self.patch(cancelled, status="cancelled")
        self.transaction("expense", "50.00", status="pending")

        self.assertEqual(self.balances()["Corrente"], ("1000.00", "950.00"))
        summary = self.client.get(reverse("dashboard-summary"), {"month": "2026-03"})
        self.assertEqual(summary.data["expense"], "0.00")
        self.assertEqual(summary.data["pending_expense"], "50.00")
        self.assertEqual(Transaction.objects.count(), 2)  # histórico preservado
        self.assertEqual(
            self.transaction(
                "expense", "1.00", transaction_date=local(2026, 3, 1)
            ).status,
            "paid",
        )
