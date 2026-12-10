from datetime import UTC, datetime

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("transactions", "0003_transaction_installment_number_and_more")]
AFTER = [("transactions", "0006_refund_type_and_status")]


class RefundStatusMigrationTests(TransactionTestCase):
    """A antiga situação "estornada" vira um estorno próprio, sem perder dados."""

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_refunded_transactions_are_split(self):
        apps = self.migrate(BEFORE)
        User = apps.get_model("users", "User")
        Account = apps.get_model("accounts", "Account")
        Category = apps.get_model("categories", "Category")
        Transaction = apps.get_model("transactions", "Transaction")

        user = User.objects.create(username="ana", email="ana@example.com")
        account = Account.objects.create(user=user, name="Corrente", type="checking")
        food = Category.objects.create(user=user, name="Mercado", type="expense")
        march = datetime(2026, 3, 10, 15, tzinfo=UTC)

        def create(**data):
            return Transaction.objects.create(
                user=user, account=account, transaction_date=march, **data
            )

        expense = create(
            type="expense",
            category=food,
            description="TV",
            amount="900.00",
            status="refunded",
        )
        income = create(
            type="income", description="Bônus", amount="50.00", status="refunded"
        )
        untouched = create(
            type="expense", description="Pão", amount="5.00", status="paid"
        )

        apps = self.migrate(AFTER)
        Transaction = apps.get_model("transactions", "Transaction")

        expense = Transaction.objects.get(pk=expense.pk)
        self.assertEqual((expense.status, expense.transaction_date), ("paid", march))
        refund = Transaction.objects.get(refund_of=expense)
        self.assertEqual(
            (refund.type, str(refund.amount), refund.category_id, refund.status),
            ("refund", "900.00", food.pk, "paid"),
        )
        self.assertEqual(refund.description, "Estorno: TV")

        # Receita estornada: a devolução vira uma despesa de mesmo valor.
        self.assertEqual(Transaction.objects.get(pk=income.pk).status, "paid")
        reversal = Transaction.objects.get(description="Estorno: Bônus")
        self.assertEqual((reversal.type, str(reversal.amount)), ("expense", "50.00"))

        self.assertEqual(Transaction.objects.get(pk=untouched.pk).status, "paid")
        self.assertEqual(Transaction.objects.count(), 5)
