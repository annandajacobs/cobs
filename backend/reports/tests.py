from django.urls import reverse

from config.testing import FinanceTestCase, local


class DashboardTests(FinanceTestCase):
    def setUp(self):
        super().setUp()
        self.transaction("income", "500.00", category=self.salary)
        self.transaction("expense", "150.00", category=self.food)
        self.transaction("expense", "50.00")
        self.transaction("expense", "80.00", status="pending")
        self.transaction("transfer", "300.00", destination_account=self.savings)
        # Último instante de fevereiro no fuso local (já é março em UTC).
        self.transaction(
            "expense", "40.00", transaction_date=local(2026, 2, 28, 23, 30)
        )
        self.transaction(
            "expense", "999.00", user=self.other_user, account=self.other_account
        )

    def get(self, name, **params):
        response = self.client.get(reverse(name), params)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_summary(self):
        data = self.get("dashboard-summary", month="2026-03")
        self.assertEqual(data["month"], "2026-03")
        self.assertEqual(data["income"], "500.00")
        self.assertEqual(data["expense"], "200.00")
        self.assertEqual(data["net"], "300.00")
        self.assertEqual(data["pending_expense"], "80.00")
        self.assertEqual(data["total_balance"], "1260.00")
        self.assertEqual(data["projected_balance"], "1180.00")
        self.assertEqual(data["previous"]["expense"], "40.00")

    def test_by_category(self):
        data = self.get("dashboard-by-category", month="2026-03")
        self.assertEqual(data["total"], "200.00")
        self.assertEqual(
            [(c["name"], c["total"], c["percentage"]) for c in data["categories"]],
            [("Alimentação", "150.00", 75.0), ("Sem categoria", "50.00", 25.0)],
        )

    def test_monthly_fills_empty_months(self):
        data = self.get("dashboard-monthly", months=3, until="2026-03")
        self.assertEqual(
            [(row["month"], row["expense"]) for row in data],
            [("2026-01", "0.00"), ("2026-02", "40.00"), ("2026-03", "200.00")],
        )

    def test_empty_month(self):
        data = self.get("dashboard-by-category", month="2020-01")
        self.assertEqual((data["total"], data["categories"]), ("0.00", []))

    def test_invalid_parameters(self):
        for name, params in (
            ("dashboard-summary", {"month": "março"}),
            ("dashboard-summary", {"month": "9999-12"}),
            ("dashboard-monthly", {"months": 100}),
            ("dashboard-by-category", {"type": "transfer"}),
        ):
            response = self.client.get(reverse(name), params)
            self.assertEqual(response.status_code, 400, params)

    def test_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(reverse("dashboard-summary"))
        self.assertEqual(response.status_code, 401)
