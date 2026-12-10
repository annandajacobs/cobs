from datetime import date
from unittest import mock

from django.urls import reverse

from config.testing import FinanceTestCase

from .models import Goal

URL = reverse("goal-list-create")


class GoalTests(FinanceTestCase):
    def setUp(self):
        super().setUp()
        # Saldo suficiente para os aportes destes testes.
        self.checking.initial_balance = "5000.00"
        self.checking.save()

    def create(self, **data):
        payload = {
            "name": "Viagem",
            "account": self.checking.pk,
            "target_amount": "1000.00",
            **data,
        }
        response = self.client.post(URL, payload)
        return response

    def contribute(self, goal, amount, **data):
        return self.client.post(
            reverse("goal-contributions", args=[goal["id"]]),
            {"amount": amount, "date": "2026-03-10", **data},
        )

    def goal(self, goal):
        return self.client.get(reverse("goal-detail", args=[goal["id"]])).data

    def test_progress_and_automatic_status(self):
        goal = self.create().data
        self.assertEqual(
            (goal["accumulated"], goal["progress"], goal["status"]),
            ("0.00", 0.0, "active"),
        )

        self.assertEqual(self.contribute(goal, "250.00").status_code, 201)
        self.assertEqual(self.contribute(goal, "500.00").status_code, 201)
        data = self.goal(goal)
        self.assertEqual(
            (data["accumulated"], data["remaining"], data["progress"]),
            ("750.00", "250.00", 75.0),
        )

        self.contribute(goal, "300.00")
        data = self.goal(goal)
        self.assertEqual((data["status"], data["progress"]), ("achieved", 100.0))
        self.assertEqual(data["remaining"], "0.00")

        # Um resgate que volta a ficar abaixo do valor reabre a meta.
        self.assertEqual(self.contribute(goal, "-100.00").status_code, 201)
        self.assertEqual(self.goal(goal)["status"], "active")

        history = self.client.get(reverse("goal-contributions", args=[goal["id"]]))
        self.assertEqual(len(history.data["results"]), 4)

    def test_withdrawal_cannot_exceed_accumulated(self):
        goal = self.create().data
        self.contribute(goal, "100.00")
        response = self.contribute(goal, "-100.01")
        self.assertEqual(response.status_code, 400)
        self.assertIn("amount", response.data)
        self.assertEqual(self.contribute(goal, "0").status_code, 400)

    def test_deleting_contribution_cannot_leave_negative_total(self):
        goal = self.create().data
        deposit = self.contribute(goal, "100.00").data
        self.contribute(goal, "-60.00")
        url = reverse("goal-contribution-detail", args=[goal["id"], deposit["id"]])
        self.assertEqual(self.client.delete(url).status_code, 400)

    def test_contributions_do_not_change_balances(self):
        transfer = self.transaction(
            "transfer", "300.00", destination_account=self.savings
        )
        before = self.client.get(reverse("dashboard-summary")).data["total_balance"]
        goal = self.create().data
        self.assertEqual(
            self.contribute(goal, "300.00", transaction=transfer.pk).status_code, 201
        )
        after = self.client.get(reverse("dashboard-summary")).data["total_balance"]
        self.assertEqual(before, after)

        # Uma movimentação comprova um único aporte, mesmo em outra meta.
        other = self.create(name="Carro").data
        response = self.contribute(other, "100.00", transaction=transfer.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn("transaction", response.data)

    def test_linked_transaction_rules(self):
        goal = self.create().data
        small = self.transaction("expense", "50.00")
        self.assertIn(
            "amount", self.contribute(goal, "60.00", transaction=small.pk).data
        )
        foreign = self.transaction(
            "expense", "50.00", user=self.other_user, account=self.other_account
        )
        self.assertIn(
            "transaction", self.contribute(goal, "10.00", transaction=foreign.pk).data
        )

    def test_cancelled_goal_rejects_contributions_and_can_be_reopened(self):
        goal = self.create().data
        url = reverse("goal-detail", args=[goal["id"]])
        self.assertEqual(
            self.client.patch(url, {"status": "cancelled"}).status_code, 200
        )
        self.assertEqual(self.contribute(goal, "10.00").status_code, 400)
        self.assertEqual(
            self.client.patch(url, {"status": "achieved"}).status_code, 400
        )
        self.assertEqual(
            self.client.patch(url, {"status": "active"}).data["status"], "active"
        )

    def test_lowering_target_completes_goal(self):
        goal = self.create().data
        self.contribute(goal, "600.00")
        response = self.client.patch(
            reverse("goal-detail", args=[goal["id"]]), {"target_amount": "500.00"}
        )
        self.assertEqual(response.data["status"], "achieved")

    @mock.patch("django.utils.timezone.localdate", return_value=date(2026, 3, 15))
    def test_monthly_needed_and_overdue(self, _):
        goal = self.create(target_date="2026-06-30").data
        self.contribute(goal, "200.00")
        # Faltam 800 em 4 meses (março a junho).
        self.assertEqual(self.goal(goal)["monthly_needed"], "200.00")
        late = self.create(name="Atrasada", target_date="2026-01-31").data
        self.assertTrue(late["is_overdue"])
        self.assertIsNone(late["monthly_needed"])

    def test_unique_name_and_isolation(self):
        self.create()
        self.assertEqual(self.create(name="VIAGEM").status_code, 400)
        foreign = Goal.objects.create(
            user=self.other_user,
            name="Alheia",
            account=self.other_account,
            target_amount="10.00",
        )
        self.assertEqual(
            self.client.get(reverse("goal-detail", args=[foreign.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.get(
                reverse("goal-contributions", args=[foreign.pk])
            ).status_code,
            404,
        )
        self.assertEqual(self.contribute({"id": foreign.pk}, "10.00").status_code, 404)


class GoalReserveTests(FinanceTestCase):
    """Aportes reservam dinheiro real: o saldo livre da conta da meta."""

    def create(self, name="Viagem", account=None, **data):
        response = self.client.post(
            URL,
            {
                "name": name,
                "account": (account or self.checking).pk,
                "target_amount": "5000.00",
                **data,
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def contribute(self, goal, amount):
        return self.client.post(
            reverse("goal-contributions", args=[goal["id"]]),
            {"amount": amount, "date": "2026-03-10"},
        )

    def account(self, account=None):
        url = reverse("account-detail", args=[(account or self.checking).pk])
        return self.client.get(url).data

    def test_account_is_required_and_owned(self):
        for data in ({"account": None}, {"account": self.other_account.pk}):
            response = self.client.post(
                URL, {"name": "X", "target_amount": "10.00", **data}
            )
            self.assertEqual(response.status_code, 400, data)
            self.assertIn("account", response.data)

    def test_contributions_are_limited_to_free_balance(self):
        trip = self.create()
        car = self.create("Carro")
        self.assertEqual(self.contribute(trip, "700.00").status_code, 201)

        response = self.contribute(car, "300.01")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["amount"],
            ["Saldo livre insuficiente em Corrente: R$ 300,00."],
        )
        self.assertEqual(self.contribute(car, "300.00").status_code, 201)

        account = self.account()
        self.assertEqual(
            (
                account["current_balance"],
                account["reserved_balance"],
                account["available_balance"],
            ),
            ("1000.00", "1000.00", "0.00"),
        )
        summary = self.client.get(reverse("dashboard-summary")).data
        self.assertEqual(
            (summary["total_balance"], summary["reserved_for_goals"]),
            ("1000.00", "1000.00"),
        )
        self.assertEqual(summary["available_balance"], "0.00")

        # Pendentes não contam como dinheiro disponível.
        self.transaction("income", "500.00", status="pending")
        self.assertEqual(self.contribute(car, "0.01").status_code, 400)
        # Resgates são sempre permitidos e liberam saldo.
        self.assertEqual(self.contribute(trip, "-200.00").status_code, 201)
        self.assertEqual(self.contribute(car, "200.00").status_code, 201)

    def test_spending_reserved_money_shows_the_shortfall(self):
        goal = self.create()
        self.contribute(goal, "800.00")
        self.transaction("expense", "500.00")  # gasta parte do reservado

        data = self.client.get(reverse("goal-detail", args=[goal["id"]])).data
        self.assertEqual(data["accumulated"], "800.00")  # histórico intacto
        self.assertEqual(data["account_shortfall"], "300.00")
        self.assertEqual(self.account()["available_balance"], "-300.00")

        self.contribute(goal, "-300.00")
        data = self.client.get(reverse("goal-detail", args=[goal["id"]])).data
        self.assertIsNone(data["account_shortfall"])

    def test_cancelling_releases_and_reactivating_requires_balance(self):
        goal = self.create()
        self.contribute(goal, "900.00")
        url = reverse("goal-detail", args=[goal["id"]])
        self.client.patch(url, {"status": "cancelled"})
        self.assertEqual(self.account()["reserved_balance"], "0.00")

        other = self.create("Carro")
        self.assertEqual(self.contribute(other, "200.00").status_code, 201)
        response = self.client.patch(url, {"status": "active"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("status", response.data)

        self.contribute(other, "-200.00")
        self.assertEqual(self.client.patch(url, {"status": "active"}).status_code, 200)

    def test_moving_the_goal_to_another_account(self):
        goal = self.create()
        self.contribute(goal, "600.00")
        url = reverse("goal-detail", args=[goal["id"]])
        response = self.client.patch(url, {"account": self.savings.pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn("account", response.data)

        self.transaction("transfer", "600.00", destination_account=self.savings)
        response = self.client.patch(url, {"account": self.savings.pk})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.account(self.savings)["reserved_balance"], "600.00")
        self.assertEqual(self.account()["reserved_balance"], "0.00")

    def test_account_with_goals_cannot_be_deleted(self):
        self.create(account=self.savings)
        url = reverse("account-detail", args=[self.savings.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 400)

    def test_legacy_goal_without_account(self):
        legacy = Goal.objects.create(user=self.user, name="Antiga", target_amount="10")
        response = self.contribute({"id": legacy.pk}, "1.00")
        self.assertEqual(response.status_code, 400)
        self.assertIn("account", response.data)
