"""Cadastros simultâneos que violam unicidade, com threads e conexões reais."""

import threading
from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from django.db import IntegrityError, connection
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Account
from categories.models import Category
from config.testing import PASSWORD, local, make_user
from transactions.models import Transaction
from transactions.services import create_transaction
from users.models import User


@contextmanager
def validation_race(model, parties=2):
    """Faz `parties` requisições validarem antes de qualquer uma gravar.

    Cada thread passa pela validação (que ainda não vê o registro da outra) e
    espera na barreira; só então todas tentam gravar. É a janela exata em que
    a verificação prévia não basta e apenas a constraint do banco protege.
    """
    barrier = threading.Barrier(parties, timeout=10)
    waited = threading.local()
    original = model.full_clean

    def full_clean(self, *args, **kwargs):
        original(self, *args, **kwargs)
        if not getattr(waited, "done", False):
            waited.done = True
            barrier.wait()

    with mock.patch.object(model, "full_clean", full_clean):
        yield


def run_concurrently(*requests):
    """Executa as funções em threads e devolve os resultados na mesma ordem."""
    results = [None] * len(requests)

    def worker(index, request):
        try:
            results[index] = request()
        except Exception as error:  # noqa: BLE001 - o teste inspeciona o erro
            results[index] = error
        finally:
            connection.close()

    threads = [
        threading.Thread(target=worker, args=(i, r)) for i, r in enumerate(requests)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    return results


class ConcurrentCreationTests(TransactionTestCase):
    def setUp(self):
        self.user = make_user("ana@example.com")

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def post_twice(self, url, data, model):
        clients = [self.client_for(self.user), self.client_for(self.user)]
        with validation_race(model):
            return run_concurrently(*(lambda c=c: c.post(url, data) for c in clients))

    def assert_one_created_one_rejected(self, responses, field, message):
        statuses = sorted(r.status_code for r in responses)
        self.assertEqual(statuses, [201, 400], responses)
        rejected = next(r for r in responses if r.status_code == 400)
        self.assertEqual(rejected.data, {field: [message]})

    def test_accounts_with_same_name(self):
        responses = self.post_twice(
            reverse("account-list-create"),
            {"name": "Corrente", "type": "checking"},
            Account,
        )
        self.assert_one_created_one_rejected(
            responses, "non_field_errors", "Você já possui uma conta com este nome."
        )
        self.assertEqual(Account.objects.count(), 1)

    def test_categories_with_same_name(self):
        responses = self.post_twice(
            reverse("category-list-create"),
            {"name": "Mercado", "type": "expense"},
            Category,
        )
        self.assert_one_created_one_rejected(
            responses,
            "non_field_errors",
            "Você já possui uma categoria com este nome e tipo.",
        )
        self.assertEqual(Category.objects.count(), 1)

    def test_registrations_with_same_email(self):
        clients = [APIClient(), APIClient()]
        data = {"email": "nova@example.com", "password": PASSWORD}
        with validation_race(User):
            responses = run_concurrently(
                *(lambda c=c: c.post(reverse("auth-register"), data) for c in clients)
            )
        statuses = sorted(r.status_code for r in responses)
        self.assertEqual(statuses, [201, 400])
        rejected = next(r for r in responses if r.status_code == 400)
        self.assertIn("email", rejected.data)
        self.assertEqual(User.objects.filter(email="nova@example.com").count(), 1)

    def test_rename_to_name_taken_concurrently(self):
        account = Account.objects.create(user=self.user, name="Antiga", type="cash")
        client = self.client_for(self.user)
        with validation_race(Account):
            responses = run_concurrently(
                lambda: client.patch(
                    reverse("account-detail", args=[account.pk]), {"name": "Nova"}
                ),
                lambda: self.client_for(self.user).post(
                    reverse("account-list-create"), {"name": "nova", "type": "cash"}
                ),
            )
        # Qualquer uma pode vencer; a outra deve ser recusada com a mensagem.
        rename, create = (r.status_code for r in responses)
        self.assertIn((rename, create), [(200, 400), (400, 201)], responses)
        rejected = next(r for r in responses if r.status_code == 400)
        self.assertEqual(
            rejected.data,
            {"non_field_errors": ["Você já possui uma conta com este nome."]},
        )
        self.assertEqual(Account.objects.filter(name__iexact="nova").count(), 1)

    def test_same_name_for_different_users_is_not_a_conflict(self):
        other = make_user("beto@example.com")
        data = {"name": "Corrente", "type": "checking"}
        url = reverse("account-list-create")
        with validation_race(Account):
            responses = run_concurrently(
                lambda: self.client_for(self.user).post(url, data),
                lambda: self.client_for(other).post(url, data),
            )
        self.assertEqual([r.status_code for r in responses], [201, 201])


class RelatedRecordRaceTests(TransactionTestCase):
    """Um registro some entre a validação e a gravação de quem o referencia."""

    def setUp(self):
        self.user = make_user("ana@example.com")
        self.account = Account.objects.create(
            user=self.user, name="Corrente", type="checking"
        )

    def test_transaction_for_account_deleted_meanwhile(self):
        original = Transaction.full_clean

        def full_clean(instance, *args, **kwargs):
            original(instance, *args, **kwargs)
            # A conta é excluída por outra requisição depois da validação.
            Account.objects.filter(pk=self.account.pk).delete()

        client = APIClient()
        client.force_authenticate(self.user)
        with mock.patch.object(Transaction, "full_clean", full_clean):
            response = client.post(
                reverse("transaction-list-create"),
                {
                    "account": self.account.pk,
                    "type": "expense",
                    "description": "Mercado",
                    "amount": "10.00",
                    "transaction_date": local(2026, 3, 10).isoformat(),
                },
            )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_account_receiving_transaction_while_being_deleted(self):
        original = Account.delete

        def delete(instance, *args, **kwargs):
            # Uma movimentação chega depois da verificação de uso da conta.
            create_transaction(
                user=self.user,
                account=instance,
                type="expense",
                description="x",
                amount="1.00",
                transaction_date=local(2026, 3, 10),
            )
            return original(instance, *args, **kwargs)

        client = APIClient()
        client.force_authenticate(self.user)
        with mock.patch.object(Account, "delete", delete):
            response = client.delete(reverse("account-detail", args=[self.account.pk]))
        self.assertEqual(response.status_code, 400, response.data)
        self.assertTrue(Account.objects.filter(pk=self.account.pk).exists())


class UnexpectedIntegrityErrorTests(TransactionTestCase):
    """Violações que não são conflitos previsíveis continuam sendo erros."""

    def test_check_constraint_violation_is_not_hidden(self):
        from config.integrity import save

        user = make_user("ana@example.com")
        account = Account.objects.create(user=user, name="Corrente", type="checking")
        broken = Transaction(
            user=user,
            account=account,
            type="transfer",
            description="sem destino",
            amount="1.00",
            transaction_date=local(2026, 3, 10),
        )
        with self.assertRaises(IntegrityError):
            save(broken, validate=lambda: None)


class PlanningRaceTests(TransactionTestCase):
    """Orçamentos, metas e recorrências sob requisições simultâneas."""

    def setUp(self):
        self.user = make_user("ana@example.com")
        self.account = Account.objects.create(
            user=self.user, name="Corrente", type="checking"
        )

    def api_client(self):
        client = APIClient()
        client.force_authenticate(self.user)
        return client

    def test_general_budgets_for_the_same_month(self):
        from budgets.models import Budget

        url = reverse("budget-list-create")
        data = {"month": "2026-03", "amount": "100.00"}
        clients = [self.api_client(), self.api_client()]
        with validation_race(Budget):
            responses = run_concurrently(
                *(lambda c=c: c.post(url, data) for c in clients)
            )
        self.assertEqual(
            sorted(r.status_code for r in responses), [201, 400], responses
        )
        rejected = next(r for r in responses if r.status_code == 400)
        self.assertEqual(
            rejected.data,
            {
                "non_field_errors": [
                    "Já existe um orçamento para esta categoria neste mês."
                ]
            },
        )
        self.assertEqual(Budget.objects.count(), 1)

    def test_simultaneous_withdrawals_cannot_exceed_accumulated(self):
        from goals.models import Goal, GoalContribution

        self.account.initial_balance = "1000.00"
        self.account.save()
        goal = Goal.objects.create(
            user=self.user, name="Viagem", account=self.account, target_amount="500"
        )
        GoalContribution.objects.create(goal=goal, amount="100.00", date="2026-03-01")
        url = reverse("goal-contributions", args=[goal.pk])
        data = {"amount": "-60.00", "date": "2026-03-10"}
        responses = run_concurrently(
            *(lambda: self.api_client().post(url, data) for _ in range(4))
        )
        self.assertEqual(sorted(r.status_code for r in responses), [201, 400, 400, 400])
        total = sum(c.amount for c in GoalContribution.objects.filter(goal=goal))
        self.assertEqual(str(total), "40.00")

    def test_simultaneous_contributions_cannot_reserve_the_same_money(self):
        from goals.models import Goal

        self.account.initial_balance = "100.00"
        self.account.save()
        goals = [
            Goal.objects.create(
                user=self.user, name=name, account=self.account, target_amount="500"
            )
            for name in ("A", "B", "C", "D")
        ]
        responses = run_concurrently(
            *(
                lambda g=g: self.api_client().post(
                    reverse("goal-contributions", args=[g.pk]),
                    {"amount": "60.00", "date": "2026-03-10"},
                )
                for g in goals
            )
        )
        self.assertEqual(sorted(r.status_code for r in responses), [201, 400, 400, 400])
        self.assertEqual(
            str(sum(c.amount for g in goals for c in g.contributions.all())), "60.00"
        )

    def test_simultaneous_refunds_cannot_exceed_the_purchase(self):
        purchase = create_transaction(
            user=self.user,
            account=self.account,
            type="expense",
            description="Compra",
            amount="100.00",
            transaction_date=local(2026, 3, 10),
        )
        url = reverse("transaction-refund", args=[purchase.pk])
        data = {"amount": "60.00", "transaction_date": local(2026, 3, 12).isoformat()}
        responses = run_concurrently(
            *(lambda: self.api_client().post(url, data) for _ in range(4))
        )
        self.assertEqual(sorted(r.status_code for r in responses), [201, 400, 400, 400])
        self.assertEqual(purchase.refunds.count(), 1)

    def test_simultaneous_generation_creates_each_occurrence_once(self):
        from recurrences.models import RecurringTransaction

        today = timezone.localdate()
        rule = RecurringTransaction.objects.create(
            user=self.user,
            account=self.account,
            type="expense",
            description="Café",
            amount="5.00",
            frequency="daily",
            start_date=today - timedelta(days=9),
            next_occurrence=today - timedelta(days=9),
        )
        url = reverse("recurrence-generate")
        responses = run_concurrently(
            *(lambda: self.api_client().post(url) for _ in range(4))
        )
        self.assertEqual([r.status_code for r in responses], [200] * 4)
        created = [r.data["created"] for r in responses]
        expected = 10 + 30  # 9 dias atrás até hoje + horizonte de 30 dias
        self.assertEqual(sum(created), expected)
        self.assertEqual(rule.occurrences.count(), expected)
        self.assertEqual(
            rule.occurrences.values("occurrence_date").distinct().count(), expected
        )

    def card(self):
        return Account.objects.create(
            user=self.user,
            name="Visa",
            type="credit_card",
            credit_limit="100.00",
            closing_day=25,
            due_day=5,
        )

    def test_simultaneous_purchases_cannot_use_the_same_limit(self):
        card = self.card()
        data = {
            "account": card.pk,
            "type": "expense",
            "description": "Compra",
            "amount": "60.00",
            "transaction_date": local(2026, 3, 10).isoformat(),
        }
        url = reverse("transaction-list-create")
        responses = run_concurrently(
            *(lambda: self.api_client().post(url, data) for _ in range(4))
        )
        self.assertEqual(sorted(r.status_code for r in responses), [201, 400, 400, 400])
        self.assertEqual(card.transactions.count(), 1)

    def test_simultaneous_payments_pay_the_invoice_once(self):
        card = self.card()
        create_transaction(
            user=self.user,
            account=card,
            type="expense",
            description="Compra",
            amount="80.00",
            transaction_date=local(2026, 3, 10),
        )
        url = reverse("account-invoice-pay", args=[card.pk, "2026-03"])
        data = {
            "account": self.account.pk,
            "payment_date": local(2026, 4, 5).isoformat(),
        }
        responses = run_concurrently(
            *(lambda: self.api_client().post(url, data) for _ in range(4))
        )
        self.assertEqual(sorted(r.status_code for r in responses), [201, 400, 400, 400])
        self.assertEqual(Transaction.objects.filter(type="transfer").count(), 1)

    def test_simultaneous_imports_do_not_duplicate_lines(self):
        data = {
            "account": self.account.pk,
            "lines": [
                {
                    "external_id": "A1:20260310:-45.90",
                    "date": "2026-03-10",
                    "amount": "45.90",
                    "type": "expense",
                    "description": "Mercado",
                }
            ],
        }
        responses = run_concurrently(
            *(
                lambda: self.api_client().post(
                    reverse("statement-import"), data, format="json"
                )
                for _ in range(4)
            )
        )
        self.assertEqual([r.status_code for r in responses], [201] * 4)
        self.assertEqual(Transaction.objects.count(), 1)
