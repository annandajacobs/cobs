from django.urls import reverse

from categories.models import Category
from config.testing import FinanceTestCase, local

from .models import Budget

URL = reverse("budget-list-create")


class BudgetTests(FinanceTestCase):
    def setUp(self):
        super().setUp()
        self.transport = Category.objects.create(
            user=self.user, name="Transporte", type=Category.Type.EXPENSE
        )

    def create(self, **data):
        payload = {"month": "2026-03", "amount": "1000.00", **data}
        return self.client.post(URL, payload)

    def budgets(self, month="2026-03"):
        response = self.client.get(URL, {"month": month})
        self.assertEqual(response.status_code, 200, response.data)
        return {row["category_name"]: row for row in response.data}

    def test_consumption_follows_transaction_status(self):
        self.create(amount="1000.00")
        self.create(category=self.food.pk, amount="200.00")
        self.create(category=self.transport.pk, amount="100.00")

        self.transaction("expense", "150.00", category=self.food)
        self.transaction("expense", "40.00", category=self.food, status="pending")
        cancelled = self.transaction(
            "expense", "500.00", category=self.food, status="pending"
        )
        self.client.patch(
            reverse("transaction-detail", args=[cancelled.pk]), {"status": "cancelled"}
        )
        # Compra e estorno integral no mesmo mês: efeito zero no gasto.
        refunded = self.transaction("expense", "300.00", category=self.food)
        self.client.post(
            reverse("transaction-refund", args=[refunded.pk]),
            {"amount": "300.00", "transaction_date": local(2026, 3, 20).isoformat()},
        )
        self.transaction("expense", "120.00", category=self.transport)
        self.transaction("expense", "30.00")  # sem categoria: só no geral
        self.transaction("income", "5000.00", category=self.salary)
        self.transaction("transfer", "700.00", destination_account=self.savings)
        self.transaction("expense", "90.00", transaction_date=local(2026, 4, 1))
        self.transaction(
            "expense", "999.00", user=self.other_user, account=self.other_account
        )

        rows = self.budgets()
        self.assertEqual(list(rows), [None, "Alimentação", "Transporte"])

        general = rows[None]
        self.assertEqual(general["spent"], "300.00")
        self.assertEqual(general["committed"], "40.00")
        self.assertEqual(general["available"], "700.00")
        self.assertEqual(general["percentage"], 30.0)
        self.assertEqual(general["level"], "ok")

        food = rows["Alimentação"]
        self.assertEqual(
            (food["spent"], food["committed"], food["available"]),
            ("150.00", "40.00", "50.00"),
        )
        self.assertEqual((food["percentage"], food["level"]), (75.0, "ok"))
        self.assertEqual(
            (food["projected_percentage"], food["projected_level"]), (95.0, "warning")
        )

        transport = rows["Transporte"]
        self.assertEqual(transport["available"], "-20.00")
        self.assertEqual(
            (transport["percentage"], transport["level"]), (120.0, "exceeded")
        )

    def test_warning_starts_at_80_percent(self):
        self.create(category=self.food.pk, amount="100.00")
        self.transaction("expense", "80.00", category=self.food)
        self.assertEqual(self.budgets()["Alimentação"]["level"], "warning")

    def test_one_budget_per_category_and_month(self):
        self.assertEqual(self.create().status_code, 201)
        duplicate = self.create(amount="50.00")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(
            duplicate.data["non_field_errors"],
            ["Já existe um orçamento para esta categoria neste mês."],
        )
        self.assertEqual(self.create(category=self.food.pk).status_code, 201)
        self.assertEqual(self.create(category=self.food.pk).status_code, 400)
        self.assertEqual(self.create(month="2026-04").status_code, 201)
        self.assertEqual(Budget.objects.count(), 3)

    def test_rejects_invalid_budgets(self):
        for data, field in (
            ({"category": self.salary.pk}, "category"),
            ({"category": self.other_category.pk}, "category"),
            ({"amount": "0"}, "amount"),
            ({"month": "2026-03-10"}, "month"),
        ):
            response = self.create(**data)
            self.assertEqual(response.status_code, 400, data)
            self.assertIn(field, response.data)

        self.food.is_active = False
        self.food.save()
        self.assertIn("category", self.create(category=self.food.pk).data)

    def test_only_the_limit_is_editable(self):
        budget = self.create(category=self.food.pk, amount="200.00").data
        url = reverse("budget-detail", args=[budget["id"]])
        response = self.client.patch(
            url, {"amount": "250.00", "month": "2026-05", "category": None}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            (
                response.data["amount"],
                response.data["month"],
                response.data["category"],
            ),
            ("250.00", "2026-03", self.food.pk),
        )
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_copy_previous_month(self):
        self.create()
        self.create(category=self.food.pk, amount="200.00")
        self.create(category=self.transport.pk, amount="100.00")
        self.transport.is_active = False
        self.transport.save()
        self.create(month="2026-04", amount="900.00")

        response = self.client.post(reverse("budget-copy"), {"month": "2026-04"})
        self.assertEqual(response.data, {"created": 1})
        rows = self.budgets("2026-04")
        self.assertEqual(list(rows), [None, "Alimentação"])
        self.assertEqual(rows[None]["amount"], "900.00")  # existente preservado

        again = self.client.post(reverse("budget-copy"), {"month": "2026-04"})
        self.assertEqual(again.data, {"created": 0})
        empty = self.client.post(reverse("budget-copy"), {"month": "2030-01"})
        self.assertEqual(empty.status_code, 400)

    def test_isolated_per_user(self):
        foreign = Budget.objects.create(
            user=self.other_user, month=local(2026, 3, 1).date(), amount="10.00"
        )
        self.assertEqual(self.budgets(), {})
        url = reverse("budget-detail", args=[foreign.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
