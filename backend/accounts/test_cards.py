"""Cartão de crédito: faturas, limite e pagamento."""

from datetime import date
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from django.urls import reverse

from config import schedule
from config.testing import FinanceTestCase, local
from goals.models import Goal
from transactions.models import Transaction

from . import services
from .models import Account

ACCOUNTS = reverse("account-list-create")


class InvoiceCalendarTests(SimpleTestCase):
    def test_purchase_up_to_closing_day_stays_in_the_month(self):
        for day, expected in (
            (date(2026, 3, 1), date(2026, 3, 1)),
            (date(2026, 3, 25), date(2026, 3, 1)),
            (date(2026, 3, 26), date(2026, 4, 1)),
            (date(2026, 12, 31), date(2027, 1, 1)),
        ):
            self.assertEqual(schedule.invoice_month(day, 25), expected, day)

    def test_due_date_is_in_the_next_month_when_due_day_is_not_after_closing(self):
        march = date(2026, 3, 1)
        self.assertEqual(schedule.closing_date(march, 25), date(2026, 3, 25))
        self.assertEqual(schedule.due_date(march, 25, 5), date(2026, 4, 5))
        self.assertEqual(schedule.due_date(march, 5, 15), date(2026, 3, 15))
        self.assertEqual(schedule.due_date(march, 10, 10), date(2026, 4, 10))


class CardTestCase(FinanceTestCase):
    def setUp(self):
        super().setUp()
        self.card = Account.objects.create(
            user=self.user,
            name="Visa",
            type=Account.Type.CREDIT_CARD,
            credit_limit="1000.00",
            closing_day=25,
            due_day=5,
        )

    def buy(self, amount, day, month=3, **extra):
        return self.transaction(
            "expense",
            amount,
            account=self.card,
            transaction_date=local(2026, month, day),
            **extra,
        )

    def account(self, account):
        return self.client.get(reverse("account-detail", args=[account.pk])).data

    def invoice(self, month, card=None):
        url = reverse("account-invoice", args=[(card or self.card).pk, month])
        return self.client.get(url)

    def pay(self, month, account=None, day=5, card=None):
        url = reverse("account-invoice-pay", args=[(card or self.card).pk, month])
        return self.client.post(
            url,
            {
                "account": (account or self.checking).pk,
                "payment_date": local(2026, 4, day).isoformat(),
            },
        )


class CardRulesTests(CardTestCase):
    def create(self, **data):
        return self.client.post(
            ACCOUNTS,
            {
                "name": "Nubank",
                "type": "credit_card",
                "credit_limit": "500.00",
                "closing_day": 10,
                "due_day": 17,
                **data,
            },
        )

    def test_card_is_created_with_limit_and_days(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["available_limit"], "500.00")
        self.assertEqual(response.data["used_limit"], "0.00")

    def test_card_requires_limit_and_days(self):
        for field in ("credit_limit", "closing_day", "due_day"):
            response = self.create(**{field: None})
            self.assertEqual(response.status_code, 400, field)
            self.assertIn(field, response.data)

    def test_days_are_limited_to_28(self):
        self.assertEqual(self.create(closing_day=29).status_code, 400)
        self.assertEqual(self.create(due_day=0).status_code, 400)

    def test_other_accounts_cannot_have_card_fields(self):
        response = self.client.post(
            ACCOUNTS, {"name": "X", "type": "checking", "credit_limit": "10.00"}
        )
        self.assertEqual(response.status_code, 400)
        plain = self.account(self.checking)
        self.assertIsNone(plain["used_limit"])
        self.assertIsNone(plain["available_limit"])

    def test_type_cannot_change_once_there_are_transactions(self):
        self.buy("10.00", 10)
        with self.assertRaises(ValidationError):
            services.update_account(
                account=self.card,
                type="checking",
                credit_limit=None,
                closing_day=None,
                due_day=None,
            )
        unused = Account.objects.create(user=self.user, name="Vazia", type="cash")
        converted = services.update_account(
            account=unused,
            type="credit_card",
            credit_limit="100.00",
            closing_day=1,
            due_day=10,
        )
        self.assertTrue(converted.is_card)

    def test_card_does_not_receive_income_nor_send_transfers(self):
        with self.assertRaises(ValidationError):
            self.transaction("income", "10.00", account=self.card)
        with self.assertRaises(ValidationError):
            self.transaction(
                "transfer", "10.00", account=self.card, destination_account=self.savings
            )

    def test_goal_cannot_be_kept_on_a_card(self):
        response = self.client.post(
            reverse("goal-list-create"),
            {"name": "Viagem", "target_amount": "500.00", "account": self.card.pk},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("account", response.data)
        self.assertFalse(Goal.objects.exists())


class InvoiceTests(CardTestCase):
    def test_purchases_fall_in_the_invoice_of_their_closing(self):
        self.assertEqual(self.buy("300.00", 25).invoice_month, date(2026, 3, 1))
        self.assertEqual(self.buy("200.00", 26).invoice_month, date(2026, 4, 1))

    def test_non_card_transactions_have_no_invoice(self):
        self.assertIsNone(self.transaction("expense", "10.00").invoice_month)

    def test_invoice_total_is_net_of_refunds_and_ignores_cancelled(self):
        first = self.buy("300.00", 10)
        self.buy("200.00", 26)
        self.buy("80.00", 11, status="pending")
        cancelled = self.buy("100.00", 12, status="pending")
        self.client.patch(
            reverse("transaction-detail", args=[cancelled.pk]), {"status": "cancelled"}
        )
        self.client.post(
            reverse("transaction-refund", args=[first.pk]),
            {"amount": "50.00", "transaction_date": local(2026, 3, 12).isoformat()},
        )

        march = self.invoice("2026-03").data
        self.assertEqual(march["total"], "330.00")  # 300 + 80 - 50
        self.assertEqual(march["charges_count"], 3)
        self.assertEqual(self.invoice("2026-04").data["total"], "200.00")
        self.assertEqual(len(march["charges"]), 3)

    def test_changing_closing_day_does_not_move_old_purchases(self):
        old = self.buy("100.00", 20)
        self.client.patch(
            reverse("account-detail", args=[self.card.pk]), {"closing_day": 10}
        )
        self.card.refresh_from_db()
        old.refresh_from_db()
        self.assertEqual(old.invoice_month, date(2026, 3, 1))
        self.assertEqual(self.buy("50.00", 20).invoice_month, date(2026, 4, 1))

    def test_editing_the_date_moves_the_purchase_to_another_invoice(self):
        purchase = self.buy("100.00", 20)
        self.client.patch(
            reverse("transaction-detail", args=[purchase.pk]),
            {"transaction_date": local(2026, 3, 28).isoformat()},
        )
        purchase.refresh_from_db()
        self.assertEqual(purchase.invoice_month, date(2026, 4, 1))

    def test_invoice_status_follows_the_calendar_and_payment(self):
        self.buy("300.00", 10)
        cases = (
            (date(2026, 3, 25), "open"),
            (date(2026, 3, 26), "closed"),
            (date(2026, 4, 5), "closed"),
            (date(2026, 4, 6), "overdue"),
        )
        for today, expected in cases:
            with mock.patch("django.utils.timezone.localdate", return_value=today):
                self.assertEqual(
                    self.invoice("2026-03").data["status"], expected, today
                )
        self.assertEqual(self.pay("2026-03").status_code, 201)
        with mock.patch(
            "django.utils.timezone.localdate", return_value=date(2026, 4, 20)
        ):
            self.assertEqual(self.invoice("2026-03").data["status"], "paid")

    def test_list_shows_the_open_invoice_even_without_purchases(self):
        with mock.patch(
            "django.utils.timezone.localdate", return_value=date(2026, 3, 15)
        ):
            rows = self.client.get(
                reverse("account-invoices", args=[self.card.pk])
            ).data
        self.assertEqual(
            [(r["month"], r["total"], r["status"]) for r in rows],
            [("2026-03", "0.00", "open")],
        )
        self.assertEqual(rows[0]["closing_date"], "2026-03-25")
        self.assertEqual(rows[0]["due_date"], "2026-04-05")

    def test_only_cards_have_invoices_and_only_for_their_owner(self):
        url = reverse("account-invoices", args=[self.checking.pk])
        self.assertEqual(self.client.get(url).status_code, 400)
        alien = Account.objects.create(
            user=self.other_user,
            name="Alheio",
            type="credit_card",
            credit_limit="100",
            closing_day=1,
            due_day=2,
        )
        self.assertEqual(
            self.client.get(reverse("account-invoices", args=[alien.pk])).status_code,
            404,
        )
        self.assertEqual(self.invoice("2026-13").status_code, 400)
        self.assertEqual(self.invoice("março").status_code, 400)


class PaymentTests(CardTestCase):
    def test_payment_moves_money_without_counting_as_expense(self):
        self.buy("300.00", 10)
        response = self.pay("2026-03")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["type"], "transfer")
        self.assertEqual(response.data["amount"], "300.00")
        self.assertEqual(response.data["invoice_month"], "2026-03-01")

        self.assertEqual(self.account(self.checking)["current_balance"], "700.00")
        card = self.account(self.card)
        self.assertEqual(card["current_balance"], "0.00")
        self.assertEqual(card["available_limit"], "1000.00")
        # A compra foi contada em março; o pagamento de abril não é despesa.
        for month, expected in (("2026-03", "300.00"), ("2026-04", "0.00")):
            summary = self.client.get(reverse("dashboard-summary"), {"month": month})
            self.assertEqual(summary.data["expense"], expected, month)

    def test_payment_settles_pending_purchases_of_the_invoice(self):
        pending = self.buy("120.00", 10, status="pending")
        self.assertEqual(self.pay("2026-03").status_code, 201)
        pending.refresh_from_db()
        self.assertEqual(pending.status, Transaction.Status.PAID)
        self.assertEqual(self.account(self.card)["current_balance"], "0.00")

    def test_invoice_cannot_be_paid_twice_or_when_empty(self):
        self.buy("300.00", 10)
        self.assertEqual(self.pay("2026-03").status_code, 201)
        self.assertEqual(self.pay("2026-03").status_code, 400)
        self.assertEqual(self.pay("2026-05").status_code, 400)
        self.assertEqual(Transaction.objects.filter(type="transfer").count(), 1)

    def test_payment_account_rules(self):
        self.buy("300.00", 10)
        other_card = Account.objects.create(
            user=self.user,
            name="Master",
            type="credit_card",
            credit_limit="500",
            closing_day=1,
            due_day=10,
        )
        self.assertEqual(self.pay("2026-03", account=other_card).status_code, 400)
        self.assertEqual(
            self.pay("2026-03", account=self.other_account).status_code, 400
        )

    def test_deleting_the_payment_reopens_the_invoice(self):
        self.buy("300.00", 10)
        payment = self.pay("2026-03").data
        self.client.delete(reverse("transaction-detail", args=[payment["id"]]))
        invoice = self.invoice("2026-03").data
        self.assertEqual(
            (invoice["remaining"], invoice["paid_amount"]), ("300.00", "0.00")
        )
        self.assertEqual(self.account(self.card)["current_balance"], "-300.00")

    def test_payment_destination_is_locked(self):
        self.buy("300.00", 10)
        payment = self.pay("2026-03").data
        response = self.client.patch(
            reverse("transaction-detail", args=[payment["id"]]),
            {"destination_account": self.savings.pk},
        )
        self.assertEqual(response.status_code, 400)


class LimitTests(CardTestCase):
    def test_limit_is_consumed_by_purchases_and_returned_by_refunds(self):
        purchase = self.buy("300.00", 10)
        self.buy("200.00", 26, status="pending")
        data = self.account(self.card)
        self.assertEqual(
            (data["used_limit"], data["available_limit"]), ("500.00", "500.00")
        )
        self.client.post(
            reverse("transaction-refund", args=[purchase.pk]),
            {"amount": "50.00", "transaction_date": local(2026, 3, 12).isoformat()},
        )
        self.assertEqual(self.account(self.card)["available_limit"], "550.00")

    def test_purchase_above_the_limit_is_rejected(self):
        self.buy("900.00", 10)
        response = self.client.post(
            reverse("transaction-list-create"),
            {
                "account": self.card.pk,
                "type": "expense",
                "description": "Demais",
                "amount": "100.01",
                "transaction_date": local(2026, 3, 11).isoformat(),
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("R$ 100,00", response.data["amount"][0])
        self.assertEqual(self.card.transactions.count(), 1)

    def test_purchase_exactly_at_the_limit_is_accepted(self):
        self.buy("1000.00", 10)
        self.assertEqual(self.account(self.card)["available_limit"], "0.00")

    def test_raising_an_amount_is_checked_but_lowering_is_not(self):
        purchase = self.buy("900.00", 10)
        url = reverse("transaction-detail", args=[purchase.pk])
        self.assertEqual(self.client.patch(url, {"amount": "1000.01"}).status_code, 400)
        self.assertEqual(self.client.patch(url, {"amount": "1000.00"}).status_code, 200)
        # Limite reduzido abaixo do uso: editar para menos continua permitido.
        self.card.credit_limit = "400.00"
        self.card.save()
        self.assertEqual(self.client.patch(url, {"amount": "500.00"}).status_code, 200)
        self.assertEqual(self.client.patch(url, {"description": "x"}).status_code, 200)

    def test_moving_a_purchase_to_a_card_is_checked(self):
        self.buy("900.00", 10)
        expense = self.transaction("expense", "200.00")
        response = self.client.patch(
            reverse("transaction-detail", args=[expense.pk]),
            {"account": self.card.pk},
        )
        self.assertEqual(response.status_code, 400)

    def test_recurrences_never_block_on_limit(self):
        self.buy("1000.00", 10)
        with mock.patch(
            "django.utils.timezone.localdate", return_value=date(2026, 3, 15)
        ):
            response = self.client.post(
                reverse("recurrence-list-create"),
                {
                    "account": self.card.pk,
                    "type": "expense",
                    "description": "Streaming",
                    "amount": "50.00",
                    "frequency": "monthly",
                    "start_date": "2026-03-20",
                },
            )
        self.assertEqual(response.status_code, 201, response.data)
        charge = self.card.transactions.get(description="Streaming")
        self.assertEqual(charge.invoice_month, date(2026, 3, 1))
        self.assertEqual(self.account(self.card)["available_limit"], "-50.00")


class CardInstallmentTests(CardTestCase):
    URL = reverse("installment-list-create")

    def create(self, total="900.00", count=3, day="2026-03-10", **extra):
        return self.client.post(
            self.URL,
            {
                "account": self.card.pk,
                "category": self.food.pk,
                "description": "Notebook",
                "total_amount": total,
                "installment_count": count,
                "first_due_date": day,
                **extra,
            },
        )

    def invoices_of(self, purchase_id):
        return [
            t.invoice_month
            for t in Transaction.objects.filter(
                installment_purchase_id=purchase_id
            ).order_by("installment_number")
        ]

    def test_installments_fall_in_consecutive_invoices(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            self.invoices_of(response.data["id"]),
            [date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1)],
        )
        for month, total in (("2026-03", "300.00"), ("2026-04", "300.00")):
            self.assertEqual(self.invoice(month).data["total"], total)

    def test_clamped_dates_do_not_shift_the_invoice(self):
        # Fechamento dia 28: a parcela de 28/02 não pode cair na fatura de fevereiro.
        self.card.closing_day = 28
        self.card.save()
        response = self.create(day="2026-01-31")
        self.assertEqual(
            self.invoices_of(response.data["id"]),
            [date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1)],
        )

    def test_whole_purchase_consumes_the_limit_until_invoices_are_paid(self):
        self.create()
        self.assertEqual(self.account(self.card)["available_limit"], "100.00")
        self.assertEqual(self.pay("2026-03").status_code, 201)
        self.assertEqual(self.account(self.card)["available_limit"], "400.00")

    def test_purchase_above_the_limit_creates_nothing(self):
        response = self.create(total="1000.01")
        self.assertEqual(response.status_code, 400)
        self.assertIn("total_amount", response.data)
        self.assertFalse(Transaction.objects.filter(account=self.card).exists())

    def test_paying_an_invoice_marks_its_installment_as_paid(self):
        purchase = self.create().data
        self.pay("2026-03")
        statuses = [
            t.status
            for t in Transaction.objects.filter(
                installment_purchase_id=purchase["id"]
            ).order_by("installment_number")
        ]
        self.assertEqual(statuses, ["paid", "pending", "pending"])
        detail = self.client.get(
            reverse("installment-detail", args=[purchase["id"]])
        ).data
        self.assertEqual((detail["paid_count"], detail["pending_count"]), (1, 2))

    def test_cancelling_releases_the_limit_of_pending_installments(self):
        purchase = self.create().data
        self.pay("2026-03")
        self.client.post(reverse("installment-cancel", args=[purchase["id"]]))
        self.assertEqual(self.account(self.card)["available_limit"], "1000.00")
        self.assertEqual(self.invoice("2026-04").data["total"], "0.00")
