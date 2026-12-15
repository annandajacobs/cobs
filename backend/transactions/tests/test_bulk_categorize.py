from datetime import date
from decimal import Decimal

from django.urls import reverse

from categories.models import Category
from config.testing import FinanceTestCase, local
from installments.services import create_purchase
from transactions import selectors, services
from transactions.models import Transaction
from transactions.services import refund_transaction


class BulkCategorizeTests(FinanceTestCase):
    url = reverse("transaction-bulk-categorize")

    def categorize(self, *items):
        return self.client.post(self.url, {"items": list(items)})

    def test_sets_existing_and_new_categories(self):
        a = self.transaction("expense", "10.00", description="Mercado")
        b = self.transaction("expense", "20.00", description="Petz")
        c = self.transaction("expense", "30.00", description="Cobasi")
        d = self.transaction("income", "40.00", description="Reembolso")

        response = self.categorize(
            {"id": a.pk, "category": self.food.pk},
            {"id": b.pk, "new_category": "Pets"},
            {"id": c.pk, "new_category": "pets"},
            {"id": d.pk, "new_category": "Pets"},
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {"updated": 4, "failed": [], "not_found": 0})
        pets = Category.objects.get(user=self.user, name="Pets", type="expense")
        income_pets = Category.objects.get(user=self.user, name="Pets", type="income")
        self.assertEqual(
            {t.pk: t.category_id for t in Transaction.objects.all()},
            {a.pk: self.food.pk, b.pk: pets.pk, c.pk: pets.pk, d.pk: income_pets.pk},
        )

    def test_refused_items_stay_and_the_rest_is_updated(self):
        chosen = self.transaction("expense", "10.00", category=self.food)
        transfer = self.transaction(
            "transfer", "10.00", destination_account=self.savings
        )
        expense = self.transaction("expense", "100.00")
        refund = refund_transaction(
            original=expense,
            amount=Decimal("40.00"),
            transaction_date=local(2026, 3, 12),
        )
        installment = create_purchase(
            user=self.user,
            account=self.checking,
            description="Geladeira",
            total_amount=Decimal("300.00"),
            installment_count=3,
            first_due_date=date(2026, 4, 10),
        ).installments.first()
        inactive = Category.objects.create(
            user=self.user, name="Antiga", type="expense", is_active=False
        )
        wrong_type = self.transaction("income", "5.00")
        stale = self.transaction("expense", "6.00")
        loose = self.transaction("expense", "7.00")

        response = self.categorize(
            {"id": chosen.pk, "new_category": "Outra"},
            {"id": transfer.pk, "new_category": "Outra"},
            {"id": refund.pk, "category": self.food.pk},
            {"id": installment.pk, "category": self.food.pk},
            {"id": wrong_type.pk, "category": self.food.pk},
            {"id": stale.pk, "category": inactive.pk},
            {"id": loose.pk, "category": self.food.pk},
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["updated"], 1)
        reasons = {f["id"]: f["reason"] for f in response.data["failed"]}
        self.assertEqual(reasons[chosen.pk], services.ALREADY_CATEGORIZED)
        for item in (transfer, refund, installment):
            self.assertEqual(reasons[item.pk], services.NOT_CATEGORIZABLE)
        self.assertIn("tipo", reasons[wrong_type.pk])
        self.assertIn("inativa", reasons[stale.pk])
        # Nada mudou nos recusados, e a categoria nova não ficou criada.
        self.assertFalse(Category.objects.filter(name="Outra").exists())
        chosen.refresh_from_db()
        self.assertEqual(chosen.category, self.food)
        self.assertIsNone(Transaction.objects.get(pk=stale.pk).category)
        self.assertEqual(Transaction.objects.get(pk=loose.pk).category, self.food)

    def test_other_users_data_is_untouched(self):
        theirs = self.transaction(
            "expense", "10.00", user=self.other_user, account=self.other_account
        )
        response = self.categorize(
            {"id": theirs.pk, "new_category": "Pets"},
            {"id": 999999, "new_category": "Pets"},
        )
        self.assertEqual(response.data, {"updated": 0, "failed": [], "not_found": 2})
        self.assertFalse(Category.objects.filter(name="Pets").exists())

        mine = self.transaction("expense", "10.00")
        response = self.categorize({"id": mine.pk, "category": self.other_category.pk})
        self.assertEqual(response.status_code, 400)

    def test_items_are_validated(self):
        t = self.transaction("expense", "10.00")
        too_many = [
            {"id": n, "category": self.food.pk}
            for n in range(1, services.MAX_BULK_CATEGORIZE + 2)
        ]
        for items in (
            [],
            [{"id": t.pk}],
            [{"id": t.pk, "category": self.food.pk, "new_category": "Pets"}],
            [{"id": t.pk, "new_category": "x" * 81}],
            [{"id": t.pk, "category": self.food.pk}] * 2,
            too_many,
        ):
            with self.subTest(items=str(items)[:60]):
                self.assertEqual(self.categorize(*items).status_code, 400)
        self.assertIsNone(Transaction.objects.get(pk=t.pk).category)


class UncategorizedSelectorTests(FinanceTestCase):
    def test_lists_only_what_can_get_a_category_newest_first(self):
        old = self.transaction("expense", "1.00", transaction_date=local(2026, 3, 1))
        new = self.transaction("income", "2.00", transaction_date=local(2026, 3, 20))
        self.transaction("expense", "3.00", category=self.food)
        cancelled = self.transaction("expense", "4.00", status="pending")
        Transaction.objects.filter(pk=cancelled.pk).update(status="cancelled")
        self.transaction("transfer", "5.00", destination_account=self.savings)
        self.transaction(
            "expense", "6.00", user=self.other_user, account=self.other_account
        )
        create_purchase(
            user=self.user,
            account=self.checking,
            description="Geladeira",
            total_amount=Decimal("300.00"),
            installment_count=3,
            first_due_date=date(2026, 4, 10),
        )
        self.assertEqual(list(selectors.uncategorized(self.user)), [new, old])
