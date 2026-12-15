from datetime import date
from decimal import Decimal

from django.urls import reverse

from config.testing import FinanceTestCase, local
from installments.services import create_purchase
from transactions.models import Transaction
from transactions.services import refund_transaction


class BulkDeleteTests(FinanceTestCase):
    url = reverse("transaction-bulk-delete")

    def delete(self, *items):
        ids = [item if isinstance(item, int) else item.pk for item in items]
        return self.client.post(self.url, {"ids": ids})

    def test_deletes_the_selected_transactions(self):
        a = self.transaction("expense", "10.00")
        b = self.transaction("income", "20.00")
        kept = self.transaction("expense", "30.00")

        response = self.delete(a, b)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {"deleted": 2, "failed": [], "not_found": 0})
        self.assertEqual(
            list(Transaction.objects.values_list("pk", flat=True)), [kept.pk]
        )

    def test_refunded_expense_goes_when_its_refund_goes_too(self):
        expense = self.transaction("expense", "100.00")
        refund = refund_transaction(
            original=expense,
            amount=Decimal("40.00"),
            transaction_date=local(2026, 3, 12),
        )

        # A despesa vem primeiro na lista, mas o estorno sai antes.
        response = self.delete(expense, refund)

        self.assertEqual(response.data["deleted"], 2)
        self.assertFalse(Transaction.objects.exists())

    def test_refused_items_stay_and_the_rest_is_deleted(self):
        expense = self.transaction("expense", "100.00")
        refund_transaction(
            original=expense,
            amount=Decimal("40.00"),
            transaction_date=local(2026, 3, 12),
        )
        purchase = create_purchase(
            user=self.user,
            account=self.checking,
            description="Geladeira",
            total_amount=Decimal("300.00"),
            installment_count=3,
            first_due_date=date(2026, 4, 10),
        )
        installment = purchase.installments.first()
        loose = self.transaction("expense", "5.00")

        response = self.delete(expense, installment, loose)

        self.assertEqual(response.data["deleted"], 1)
        reasons = {f["id"]: f["reason"] for f in response.data["failed"]}
        self.assertIn("estornos", reasons[expense.pk])
        self.assertIn("Parcelas", reasons[installment.pk])
        self.assertFalse(Transaction.objects.filter(pk=loose.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=expense.pk).exists())

    def test_other_users_transactions_are_untouched(self):
        theirs = self.transaction(
            "expense", "10.00", user=self.other_user, account=self.other_account
        )
        response = self.delete(theirs, 999999)
        self.assertEqual(response.data, {"deleted": 0, "failed": [], "not_found": 2})
        self.assertTrue(Transaction.objects.filter(pk=theirs.pk).exists())

    def test_validates_the_list(self):
        for ids in ([], ["x"], [0], list(range(1, 102))):
            with self.subTest(ids=str(ids)[:20]):
                response = self.client.post(self.url, {"ids": ids})
                self.assertEqual(response.status_code, 400)

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(self.url, {"ids": [1]}).status_code, 401)
