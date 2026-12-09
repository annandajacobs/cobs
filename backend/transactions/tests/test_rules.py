from django.db import IntegrityError
from django.urls import reverse

from config.testing import FinanceTestCase, local
from transactions.models import Transaction


class TransactionRuleTests(FinanceTestCase):
    url = reverse("transaction-list-create")

    def detail(self, transaction):
        return reverse("transaction-detail", args=[transaction.pk])

    def payload(self, **extra):
        return {
            "account": self.checking.pk,
            "type": "expense",
            "description": "Mercado",
            "amount": "10.00",
            "transaction_date": local(2026, 3, 10).isoformat(),
            **extra,
        }

    def assert_rejected(self, field, **extra):
        response = self.client.post(self.url, self.payload(**extra), format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn(field, response.data)

    def test_rejects_invalid_combinations(self):
        self.assert_rejected("amount", amount="0")
        self.assert_rejected("amount", amount="-5")
        self.assert_rejected("destination_account", destination_account=self.savings.pk)
        self.assert_rejected(
            "destination_account",
            type="transfer",
            destination_account=self.checking.pk,
        )
        self.assert_rejected(
            "destination_account",
            type="transfer",
            destination_account=self.other_account.pk,
        )
        self.assert_rejected("category", category=self.other_category.pk)
        self.assert_rejected("category", category=self.salary.pk)
        self.assert_rejected(
            "category",
            type="transfer",
            destination_account=self.savings.pk,
            category=self.food.pk,
        )
        self.assertEqual(Transaction.objects.count(), 0)

    def test_inactive_records_keep_old_entries_editable(self):
        old = self.transaction("expense", "10.00", category=self.food)
        self.checking.is_active = False
        self.checking.save()
        self.food.is_active = False
        self.food.save()

        response = self.client.patch(self.detail(old), {"description": "Corrigida"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assert_rejected("account")
        self.assert_rejected("category", account=self.savings.pk, category=self.food.pk)

    def test_changing_to_transfer_requires_clearing_category(self):
        entry = self.transaction("expense", "10.00", category=self.food)
        change = {"type": "transfer", "destination_account": self.savings.pk}
        response = self.client.patch(self.detail(entry), change, format="json")
        self.assertEqual(response.status_code, 400)

        change["category"] = None
        response = self.client.patch(self.detail(entry), change, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def test_database_rejects_transfer_without_destination(self):
        with self.assertRaises(IntegrityError):
            Transaction.objects.create(
                user=self.user,
                account=self.checking,
                type="transfer",
                description="x",
                amount="1.00",
                transaction_date=local(2026, 3, 10),
            )

    def test_delete_and_isolation(self):
        mine = self.transaction("expense", "10.00")
        theirs = self.transaction(
            "expense", "10.00", user=self.other_user, account=self.other_account
        )
        self.assertEqual(self.client.delete(self.detail(theirs)).status_code, 404)
        self.assertEqual(self.client.delete(self.detail(mine)).status_code, 204)
        self.assertEqual(list(Transaction.objects.all()), [theirs])

    def test_filters(self):
        self.transaction("expense", "10.00", category=self.food, description="Pão")
        self.transaction("income", "99.00", transaction_date=local(2026, 4, 30, 23, 30))
        self.transaction("transfer", "5.00", destination_account=self.savings)

        def count(**params):
            return self.client.get(self.url, params).data["count"]

        self.assertEqual(count(), 3)
        self.assertEqual(count(type="expense"), 1)
        self.assertEqual(count(category=self.food.pk), 1)
        self.assertEqual(count(account=self.savings.pk), 1)
        self.assertEqual(count(search="pão"), 1)
        # A data é avaliada no fuso local, não em UTC.
        self.assertEqual(count(date_from="2026-04-01", date_to="2026-04-30"), 1)
        # Filtrar pela conta de outro usuário não revela nada.
        self.assertEqual(count(account=self.other_account.pk), 0)

    def test_pagination(self):
        for _ in range(3):
            self.transaction("expense", "1.00")
        data = self.client.get(self.url, {"page_size": 2}).data
        self.assertEqual((data["count"], len(data["results"])), (3, 2))
