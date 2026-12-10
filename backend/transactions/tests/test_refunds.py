from django.urls import reverse

from config.testing import FinanceTestCase, local
from transactions.models import Transaction


class RefundTests(FinanceTestCase):
    """Estornos são movimentações próprias, na data em que o dinheiro volta."""

    def setUp(self):
        super().setUp()
        # Compra de março, estornada em abril.
        self.purchase = self.transaction("expense", "300.00", category=self.food)

    def refund(self, original=None, **data):
        payload = {
            "amount": "100.00",
            "transaction_date": local(2026, 4, 5).isoformat(),
            **data,
        }
        return self.client.post(
            reverse("transaction-refund", args=[(original or self.purchase).pk]),
            payload,
        )

    def get(self, name, **params):
        return self.client.get(reverse(name), params).data

    def test_refund_keeps_the_purchase_month_intact(self):
        response = self.refund()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            (
                response.data["type"],
                response.data["category"],
                response.data["refund_of"],
            ),
            ("refund", self.food.pk, self.purchase.pk),
        )
        self.assertEqual(response.data["description"], "Estorno: expense 300.00")

        march = self.get("dashboard-summary", month="2026-03")
        april = self.get("dashboard-summary", month="2026-04")
        self.assertEqual(march["expense"], "300.00")  # o passado não muda
        self.assertEqual((april["expense"], april["refunds"]), ("-100.00", "100.00"))
        self.assertEqual(april["income"], "0.00")  # estorno não é receita

        account = self.client.get(reverse("account-detail", args=[self.checking.pk]))
        self.assertEqual(account.data["current_balance"], "800.00")

        monthly = self.get("dashboard-monthly", months=2, until="2026-04")
        self.assertEqual([m["expense"] for m in monthly], ["300.00", "-100.00"])

    def test_refund_reduces_the_category_of_its_month(self):
        self.transaction(
            "expense", "250.00", category=self.food, transaction_date=local(2026, 4, 10)
        )
        self.refund()
        data = self.get("dashboard-by-category", month="2026-04")
        self.assertEqual(data["total"], "150.00")
        self.assertEqual(
            [(c["name"], c["total"]) for c in data["categories"]],
            [("Alimentação", "150.00")],
        )

        self.client.post(
            reverse("budget-list-create"),
            {"category": self.food.pk, "month": "2026-04", "amount": "200.00"},
        )
        budget = self.client.get(reverse("budget-list-create"), {"month": "2026-04"})
        self.assertEqual(budget.data[0]["spent"], "150.00")

    def test_partial_refunds_cannot_exceed_the_purchase(self):
        self.assertEqual(self.refund(amount="200.00").status_code, 201)
        self.assertEqual(
            self.refund(amount="100.00", status="pending").status_code, 201
        )
        response = self.refund(amount="0.01")
        self.assertEqual(response.status_code, 400)
        self.assertIn("amount", response.data)

        listed = self.client.get(reverse("transaction-detail", args=[self.purchase.pk]))
        self.assertEqual(listed.data["refunded_amount"], "300.00")

        # Cancelar o estorno pendente libera o valor.
        pending = Transaction.objects.get(type="refund", status="pending")
        url = reverse("transaction-detail", args=[pending.pk])
        self.assertEqual(
            self.client.patch(url, {"status": "cancelled"}).status_code, 200
        )
        self.assertEqual(self.refund(amount="100.00").status_code, 201)
        # Reativar o cancelado agora ultrapassaria o valor da compra.
        self.assertEqual(self.client.patch(url, {"status": "pending"}).status_code, 400)

    def test_editing_a_refund(self):
        refund = self.refund().data
        url = reverse("transaction-detail", args=[refund["id"]])
        self.assertEqual(self.client.patch(url, {"amount": "300.01"}).status_code, 400)
        self.assertEqual(self.client.patch(url, {"amount": "120.00"}).status_code, 200)
        for data in ({"type": "income"}, {"category": self.salary.pk}):
            self.assertEqual(self.client.patch(url, data).status_code, 400, data)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_refunded_purchase_is_protected(self):
        self.refund(amount="100.00")
        url = reverse("transaction-detail", args=[self.purchase.pk])
        for data in ({"amount": "99.99"}, {"status": "pending"}, {"type": "income"}):
            self.assertEqual(self.client.patch(url, data).status_code, 400, data)
        self.assertEqual(self.client.patch(url, {"amount": "350.00"}).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 400)

    def test_only_paid_expenses_of_the_user_are_refundable(self):
        pending = self.transaction("expense", "10.00", status="pending")
        income = self.transaction("income", "10.00")
        transfer = self.transaction(
            "transfer", "10.00", destination_account=self.savings
        )
        for original in (pending, income, transfer):
            self.assertEqual(self.refund(original, amount="1.00").status_code, 400)

        foreign = self.transaction(
            "expense", "10.00", user=self.other_user, account=self.other_account
        )
        self.assertEqual(self.refund(foreign, amount="1.00").status_code, 404)
        response = self.refund(account=self.other_account.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn("account", response.data)

    def test_refund_to_another_account(self):
        response = self.refund(account=self.savings.pk)
        self.assertEqual(response.data["account"], self.savings.pk)
