from decimal import Decimal

from django.urls import reverse

from config.testing import FinanceTestCase

from .models import Account


class AccountAPITests(FinanceTestCase):
    url = reverse("account-list-create")

    def detail(self, account):
        return reverse("account-detail", args=[account.pk])

    def balances(self):
        return {
            row["name"]: (row["current_balance"], row["projected_balance"])
            for row in self.client.get(self.url).data
        }

    def test_balances_follow_every_kind_of_transaction(self):
        self.transaction("income", "500.00")
        self.transaction("expense", "200.00")
        self.transaction("expense", "50.00", status="pending")
        self.transaction("transfer", "300.00", destination_account=self.savings)

        self.assertEqual(
            self.balances(),
            {
                "Corrente": ("1000.00", "950.00"),
                "Poupança": ("300.00", "300.00"),
            },
        )

    def test_create_returns_balance(self):
        response = self.client.post(
            self.url,
            {"name": "Carteira", "type": "cash", "initial_balance": "12.50"},
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["current_balance"], "12.50")
        self.assertEqual(Account.objects.get(name="Carteira").user, self.user)

    def test_duplicate_name_is_rejected_ignoring_case(self):
        response = self.client.post(self.url, {"name": "CORRENTE", "type": "cash"})
        self.assertEqual(response.status_code, 400)

    def test_other_users_account_is_invisible(self):
        url = self.detail(self.other_account)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "x"}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_only_unused_accounts_can_be_deleted(self):
        self.transaction("transfer", "1.00", destination_account=self.savings)
        for account in (self.checking, self.savings):
            self.assertEqual(self.client.delete(self.detail(account)).status_code, 400)
        unused = Account.objects.create(user=self.user, name="Nova", type="cash")
        self.assertEqual(self.client.delete(self.detail(unused)).status_code, 204)

    def test_deleting_user_removes_all_their_data(self):
        self.transaction("expense", "1.00", category=self.food)
        self.user.delete()
        self.assertEqual(list(Account.objects.all()), [self.other_account])

    def test_requires_authentication(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_balance_keeps_cents(self):
        self.transaction("expense", "0.10")
        self.transaction("expense", "0.20")
        self.assertEqual(Decimal(self.balances()["Corrente"][0]), Decimal("999.70"))


class BalanceAdjustmentTests(FinanceTestCase):
    url = reverse("account-list-create")

    def patch(self, account, data):
        return self.client.patch(reverse("account-detail", args=[account.pk]), data)

    def test_sets_the_current_balance_without_creating_transactions(self):
        self.transaction("income", "500.00")
        self.transaction("expense", "200.00")
        self.transaction("expense", "50.00", status="pending")
        before = self.client.get(reverse("dashboard-summary"), {"month": "2026-03"})

        response = self.patch(self.checking, {"current_balance": "1234.56"})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["current_balance"], "1234.56")
        # A pendente continua de fora do atual e dentro do previsto.
        self.assertEqual(response.data["projected_balance"], "1184.56")
        self.checking.refresh_from_db()
        self.assertEqual(self.checking.initial_balance, Decimal("934.56"))
        self.assertEqual(self.checking.transactions.count(), 3)
        after = self.client.get(reverse("dashboard-summary"), {"month": "2026-03"})
        for field in ("income", "expense", "net"):
            self.assertEqual(after.data[field], before.data[field])

    def test_can_go_negative_and_ignores_unchanged_fields(self):
        response = self.patch(
            self.checking, {"name": "Conta principal", "current_balance": "-10.00"}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            (response.data["name"], response.data["current_balance"]),
            ("Conta principal", "-10.00"),
        )

    def test_new_account_starts_with_the_current_balance(self):
        response = self.client.post(
            self.url, {"name": "Carteira", "type": "cash", "current_balance": "80.00"}
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["initial_balance"], "80.00")
        self.assertEqual(response.data["current_balance"], "80.00")

    def test_rejects_both_balances_or_cards(self):
        card = Account.objects.create(
            user=self.user,
            name="Visa",
            type=Account.Type.CREDIT_CARD,
            credit_limit="1000.00",
            closing_day=10,
            due_day=20,
        )
        cases = [
            (self.checking, {"current_balance": "1", "initial_balance": "2"}),
            (card, {"current_balance": "100.00"}),
        ]
        for account, data in cases:
            with self.subTest(data=data):
                response = self.patch(account, data)
                self.assertEqual(response.status_code, 400)
                self.assertIn("current_balance", response.data)
        self.checking.refresh_from_db()
        self.assertEqual(self.checking.initial_balance, Decimal("1000.00"))
