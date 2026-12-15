from datetime import date
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from accounts.models import Account
from categories.models import Category
from config.testing import FinanceTestCase, local
from transactions.models import Transaction

from . import common, ofx, tabular

PREVIEW = reverse("statement-preview")
IMPORT = reverse("statement-import")


def line(amount, day="20260310", fitid="A1", memo="Mercado Central", name=""):
    tags = [
        ("TRNTYPE", "OTHER"),
        ("DTPOSTED", f"{day}120000[-3:BRT]"),
        ("TRNAMT", amount),
        ("FITID", fitid),
        ("NAME", name),
        ("MEMO", memo),
    ]
    body = "".join(f"<{tag}>{value}\n" for tag, value in tags if value)
    return f"<STMTTRN>\n{body}</STMTTRN>\n"


def statement(*lines, encoding="utf-8"):
    """Extrato no formato SGML (OFX 1.x), o mais comum nos bancos."""
    text = (
        "OFXHEADER:100\nDATA:OFXSGML\nENCODING:USASCII\n\n"
        "<OFX>\n<BANKMSGSRSV1>\n<STMTTRNRS>\n<STMTRS>\n<BANKTRANLIST>\n"
        + "".join(lines)
        + "</BANKTRANLIST>\n</STMTRS>\n</STMTTRNRS>\n</BANKMSGSRSV1>\n</OFX>\n"
    )
    return text.encode(encoding)


class ParserTests(SimpleTestCase):
    def test_reads_sgml_lines(self):
        [first, second] = ofx.parse(
            statement(line("-45.90"), line("1500.00", fitid="A2", memo="Salário"))
        )
        self.assertEqual(
            (first.date, first.amount, first.description),
            (date(2026, 3, 10), Decimal("-45.90"), "Mercado Central"),
        )
        self.assertEqual(second.amount, Decimal("1500.00"))

    def test_reads_xml_lines_and_entities(self):
        content = (
            b'<?xml version="1.0"?><OFX><STMTRS><BANKTRANLIST><STMTTRN>'
            b"<DTPOSTED>20260310</DTPOSTED><TRNAMT>-10.00</TRNAMT>"
            b"<FITID>x</FITID><MEMO>Bar &amp; Cia</MEMO>"
            b"</STMTTRN></BANKTRANLIST></STMTRS></OFX>"
        )
        self.assertEqual(ofx.parse(content)[0].description, "Bar & Cia")

    def test_accepts_latin1_and_decimal_comma(self):
        content = statement(
            line("-1.234,56", memo="Padaria São João"), encoding="cp1252"
        )
        [parsed] = ofx.parse(content)
        self.assertEqual(parsed.amount, Decimal("-1234.56"))
        self.assertEqual(parsed.description, "Padaria São João")

    def test_joins_name_and_memo(self):
        [parsed] = ofx.parse(statement(line("-1.00", name="PIX", memo="Maria")))
        self.assertEqual(parsed.description, "PIX - Maria")

    def test_ids_do_not_depend_on_the_other_lines_of_the_file(self):
        alone = ofx.parse(statement(line("-20.00", fitid="R")))
        together = ofx.parse(
            statement(line("-99.00", fitid="R"), line("-20.00", fitid="R"))
        )
        self.assertEqual(alone[0].external_id, together[1].external_id)
        self.assertNotEqual(together[0].external_id, together[1].external_id)

    def test_identical_lines_and_missing_fitid_stay_distinct(self):
        lines = ofx.parse(statement(line("-5.00", fitid=""), line("-5.00", fitid="")))
        self.assertEqual(len({item.external_id for item in lines}), 2)

    def test_zero_lines_are_ignored(self):
        lines = ofx.parse(statement(line("0.00"), line("-1.00", fitid="B")))
        self.assertEqual(len(lines), 1)

    def test_rejects_what_it_cannot_import(self):
        for content, message in (
            (b"data;valor\n", ofx.NOT_OFX),
            (b"<OFX><STMTRS></STMTRS><STMTRS></STMTRS></OFX>", ofx.MANY_ACCOUNTS),
            (statement(), common.EMPTY),
            (statement(line("abc")), common.BAD_LINE.format(number=1)),
            (
                statement(line("-1.00", day="20261340")),
                common.BAD_LINE.format(number=1),
            ),
            (statement(line("NaN")), common.BAD_LINE.format(number=1)),
        ):
            with self.assertRaisesMessage(common.ParseError, message):
                ofx.parse(content)


class ImportTestCase(FinanceTestCase):
    def preview(self, content, account=None):
        return self.client.post(
            PREVIEW,
            {
                "account": (account or self.checking).pk,
                "file": SimpleUploadedFile("extrato.ofx", content),
            },
            format="multipart",
        )

    def confirm(self, lines, account=None):
        return self.client.post(
            IMPORT, {"account": (account or self.checking).pk, "lines": lines}
        )

    def lines_of(self, content, account=None):
        response = self.preview(content, account)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["lines"]

    def balance(self):
        url = reverse("account-detail", args=[self.checking.pk])
        return self.client.get(url).data["current_balance"]


class PreviewTests(ImportTestCase):
    def test_shows_lines_without_saving(self):
        lines = self.lines_of(
            statement(line("-45.90"), line("100.00", fitid="A2", memo="Depósito"))
        )
        self.assertEqual(
            [(item["type"], item["amount"], item["status"]) for item in lines],
            [("expense", "45.90", "new"), ("income", "100.00", "new")],
        )
        self.assertFalse(Transaction.objects.exists())

    def test_flags_entries_already_typed_by_hand_once_each(self):
        self.transaction("expense", "45.90")
        lines = self.lines_of(
            statement(line("-45.90"), line("-45.90", fitid="A2", memo="Outro"))
        )
        self.assertEqual([item["status"] for item in lines], ["match", "new"])

    def test_flags_transfers_in_both_directions(self):
        self.transaction("transfer", "30.00", destination_account=self.savings)
        out = self.lines_of(statement(line("-30.00")))
        into = self.lines_of(statement(line("30.00")), self.savings)
        self.assertEqual(out[0]["status"], "match")
        self.assertEqual(into[0]["status"], "match")

    def test_distant_day_or_other_direction_is_not_a_match(self):
        self.transaction("expense", "45.90", transaction_date=local(2026, 3, 1))
        self.transaction("income", "45.90")
        self.assertEqual(self.lines_of(statement(line("-45.90")))[0]["status"], "new")

    def test_rejects_card_inactive_and_foreign_accounts(self):
        card = self.client.post(
            reverse("account-list-create"),
            {
                "name": "Visa",
                "type": "credit_card",
                "credit_limit": "100.00",
                "closing_day": 1,
                "due_day": 10,
            },
        ).data
        self.savings.is_active = False
        self.savings.save()
        content = statement(line("-1.00"))
        for pk in (card["id"], self.savings.pk, self.other_account.pk):
            response = self.client.post(
                PREVIEW,
                {"account": pk, "file": SimpleUploadedFile("e.ofx", content)},
                format="multipart",
            )
            self.assertEqual(response.status_code, 400, pk)
            self.assertIn("account", response.data)

    def test_rejects_invalid_and_oversized_files(self):
        self.assertIn("file", self.preview(b"nada").data)
        self.assertIn("file", self.preview(b"x" * (2 * 1024 * 1024 + 1)).data)


class ImportTests(ImportTestCase):
    content = statement(line("-45.90"), line("100.00", fitid="A2", memo="Depósito"))

    def test_creates_paid_transactions_with_the_chosen_category(self):
        lines = self.lines_of(self.content)
        lines[0]["category"] = self.food.pk
        response = self.confirm(lines)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {"created": 2, "matched": 0, "skipped": 0})
        expense = Transaction.objects.get(type="expense")
        self.assertEqual(
            (expense.status, expense.category, expense.description),
            ("paid", self.food, "Mercado Central"),
        )
        self.assertEqual(self.balance(), "1054.10")

    def test_importing_the_same_file_again_creates_nothing(self):
        lines = self.lines_of(self.content)
        self.confirm(lines)
        again = self.lines_of(self.content)
        self.assertEqual({item["status"] for item in again}, {"imported"})
        self.assertEqual(
            self.confirm(lines).data, {"created": 0, "matched": 0, "skipped": 2}
        )
        self.assertEqual(Transaction.objects.count(), 2)

    def test_overlapping_period_only_adds_the_new_lines(self):
        self.confirm(self.lines_of(statement(line("-45.90"))))
        lines = self.lines_of(self.content)
        self.assertEqual([item["status"] for item in lines], ["imported", "new"])

    def test_the_same_file_may_go_to_another_account(self):
        self.confirm(self.lines_of(self.content))
        lines = self.lines_of(self.content, self.savings)
        self.assertEqual({item["status"] for item in lines}, {"new"})

    def test_deleted_transaction_can_be_imported_again(self):
        self.confirm(self.lines_of(statement(line("-45.90"))))
        Transaction.objects.get().delete()
        self.assertEqual(self.lines_of(statement(line("-45.90")))[0]["status"], "new")

    def test_moving_a_transaction_to_another_account_drops_its_id(self):
        self.confirm(self.lines_of(statement(line("-45.90"))))
        imported = Transaction.objects.get()
        self.client.patch(
            reverse("transaction-detail", args=[imported.pk]),
            {"account": self.savings.pk},
        )
        imported.refresh_from_db()
        self.assertEqual(imported.external_id, "")

    def test_one_invalid_line_saves_nothing(self):
        lines = self.lines_of(self.content)
        lines[1]["category"] = self.food.pk  # categoria de despesa numa receita
        response = self.confirm(lines)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Depósito", str(response.data))
        self.assertFalse(Transaction.objects.exists())

    def test_foreign_category_and_account_are_rejected(self):
        lines = self.lines_of(statement(line("-45.90")))
        lines[0]["category"] = self.other_category.pk
        self.assertEqual(self.confirm(lines).status_code, 400)
        del lines[0]["category"]
        self.assertEqual(self.confirm(lines, self.other_account).status_code, 400)
        self.assertFalse(Transaction.objects.exists())


class NewCategoryImportTests(ImportTestCase):
    content = statement(
        line("-45.90", memo="Petz"),
        line("-20.00", fitid="A2", memo="Cobasi"),
    )

    def test_creates_the_new_category_once_with_the_import(self):
        lines = self.lines_of(self.content)
        for item in lines:
            item["new_category"] = "Pets"
        response = self.confirm(lines)
        self.assertEqual(response.status_code, 201, response.data)
        pets = Category.objects.get(user=self.user, name="Pets")
        self.assertEqual(pets.type, "expense")
        self.assertRegex(pets.color, r"^#[0-9a-f]{6}$")
        self.assertEqual(
            list(Transaction.objects.values_list("category", flat=True)),
            [pets.pk, pets.pk],
        )

    def test_an_existing_name_is_reused(self):
        lines = self.lines_of(self.content)
        lines[0]["new_category"] = "alimentação"
        self.assertEqual(self.confirm(lines).status_code, 201)
        self.assertEqual(
            Transaction.objects.get(description="Petz").category, self.food
        )
        self.assertEqual(Category.objects.filter(user=self.user).count(), 2)

    def test_a_failed_import_creates_no_category(self):
        lines = self.lines_of(self.content)
        lines[0]["new_category"] = "Pets"
        lines[1]["category"] = self.salary.pk  # receita numa despesa
        self.assertEqual(self.confirm(lines).status_code, 400)
        self.assertFalse(Category.objects.filter(name="Pets").exists())

    def test_inactive_or_doubled_choices_are_rejected(self):
        Category.objects.create(
            user=self.user, name="Pets", type="expense", is_active=False
        )
        lines = self.lines_of(self.content)[:1]
        lines[0]["new_category"] = "Pets"
        response = self.confirm(lines)
        self.assertEqual(response.status_code, 400)
        self.assertIn("inativa", str(response.data))
        lines[0].update(new_category="Outra", category=self.food.pk)
        self.assertEqual(self.confirm(lines).status_code, 400)
        self.assertFalse(Transaction.objects.exists())


class MatchingTests(ImportTestCase):
    def apply(self, content, account=None, **changes):
        """Confirma as sugestões da prévia, como a tela faz."""
        lines = []
        for item in self.lines_of(content, account):
            data = {
                key: item[key]
                for key in ("external_id", "date", "amount", "type", "description")
            }
            data["action"] = item["suggested_action"]
            if item["match"]:
                data["transaction"] = item["match"]["id"]
            if item["invoice"]:
                data.update(
                    card=item["invoice"]["card"], month=item["invoice"]["month"]
                )
            if item["suggested_account"]:
                data["counterpart"] = item["suggested_account"]
            data["category"] = item["suggested_category"]
            data.update(changes)
            lines.append(data)
        return self.confirm(lines, account)

    def card(self):
        data = {
            "name": "Visa",
            "type": "credit_card",
            "credit_limit": "1000.00",
            "closing_day": 25,
            "due_day": 5,
        }
        return self.client.post(reverse("account-list-create"), data).data["id"]

    def test_pending_entry_is_settled_on_the_statement_date(self):
        bill = self.transaction(
            "expense",
            "120.00",
            status="pending",
            category=self.food,
            transaction_date=local(2026, 3, 6),
        )
        content = statement(line("-120.00", memo="DEBITO AUTOMATICO"))
        [item] = self.lines_of(content)
        self.assertEqual(
            (item["status"], item["match"]["id"], item["match"]["status"]),
            ("match", bill.pk, "pending"),
        )
        response = self.apply(content)
        self.assertEqual(response.data, {"created": 0, "matched": 1, "skipped": 0})
        bill.refresh_from_db()
        self.assertEqual(
            (bill.status, bill.transaction_date, bill.category, bill.description),
            ("paid", local(2026, 3, 10), self.food, "expense 120.00"),
        )
        self.assertEqual(Transaction.objects.count(), 1)
        self.assertEqual(self.lines_of(content)[0]["status"], "imported")

    def test_paid_entry_keeps_its_date_and_is_recognised_later(self):
        typed = self.transaction("expense", "45.90", transaction_date=local(2026, 3, 8))
        content = statement(line("-45.90"))
        self.apply(content)
        typed.refresh_from_db()
        self.assertEqual(typed.transaction_date, local(2026, 3, 8))
        self.assertEqual(self.balance(), "954.10")
        self.assertEqual(self.lines_of(content)[0]["status"], "imported")

    def test_pending_window_is_wider_than_the_paid_one(self):
        day = local(2026, 3, 5)
        self.transaction("expense", "45.90", transaction_date=day)
        content = statement(line("-45.90"))
        self.assertEqual(self.lines_of(content)[0]["status"], "new")
        self.transaction("expense", "45.90", status="pending", transaction_date=day)
        self.assertEqual(self.lines_of(content)[0]["status"], "match")

    def test_each_entry_goes_to_the_closest_line(self):
        typed = self.transaction(
            "expense", "10.00", transaction_date=local(2026, 3, 12)
        )
        lines = self.lines_of(
            statement(
                line("-10.00", day="20260310", fitid="a"),
                line("-10.00", day="20260312", fitid="b"),
            )
        )
        self.assertEqual([item["status"] for item in lines], ["new", "match"])
        self.assertEqual(lines[1]["match"]["id"], typed.pk)

    def test_transfer_is_entered_once_for_both_statements(self):
        out = statement(line("-200.00", memo="TED para poupança"))
        into = statement(line("200.00", fitid="Z9", memo="TED recebida"))
        self.apply(out, action="transfer", counterpart=self.savings.pk, category=None)
        [item] = self.lines_of(into, self.savings)
        self.assertEqual(item["status"], "match")
        response = self.apply(into, self.savings)
        self.assertEqual(response.data, {"created": 0, "matched": 1, "skipped": 0})
        transfer = Transaction.objects.get()
        self.assertEqual(
            (transfer.account, transfer.destination_account),
            (self.checking, self.savings),
        )
        self.assertEqual(self.lines_of(out)[0]["status"], "imported")
        self.assertEqual(self.lines_of(into, self.savings)[0]["status"], "imported")

    def test_incoming_transfer_can_be_registered_first(self):
        into = statement(line("200.00"))
        response = self.apply(
            into, action="transfer", counterpart=self.savings.pk, category=None
        )
        self.assertEqual(response.status_code, 201, response.data)
        transfer = Transaction.objects.get()
        self.assertEqual(
            (transfer.account, transfer.destination_account),
            (self.savings, self.checking),
        )
        self.assertEqual(self.lines_of(into)[0]["status"], "imported")
        out = self.lines_of(statement(line("-200.00", fitid="s")), self.savings)
        self.assertEqual(out[0]["status"], "match")

    def test_same_description_suggests_the_same_transfer(self):
        memo = "Aplicação automática 03/03"
        self.apply(
            statement(line("-50.00", memo=memo)),
            action="transfer",
            counterpart=self.savings.pk,
            category=None,
        )
        [item] = self.lines_of(
            statement(line("-70.00", fitid="n", memo="APLICACAO AUTOMATICA 04/04"))
        )
        self.assertEqual(
            (item["suggested_action"], item["suggested_account"]),
            ("transfer", self.savings.pk),
        )

    def test_suggests_the_last_category_used_with_the_description(self):
        other = Category.objects.create(user=self.user, name="Casa", type="expense")
        for day, category in ((1, self.food), (2, other)):
            self.transaction(
                "expense",
                "1.00",
                category=category,
                description="Mercado Central",
                transaction_date=local(2026, 1, day),
            )
        content = statement(
            line("-45.90", memo="MERCADO CENTRAL 0042"),
            line("45.90", fitid="B", memo="Mercado Central"),
        )
        expense, income = self.lines_of(content)
        self.assertEqual(expense["suggested_category"], other.pk)
        self.assertIsNone(income["suggested_category"])
        other.is_active = False
        other.save()
        self.assertEqual(self.lines_of(content)[0]["suggested_category"], self.food.pk)

    def test_statement_line_pays_the_invoice(self):
        card = self.card()
        self.transaction("expense", "300.00", account=Account.objects.get(pk=card))
        content = statement(line("-300.00", day="20260405", memo="PAGTO FATURA"))
        [item] = self.lines_of(content)
        self.assertEqual(
            (item["suggested_action"], item["invoice"]["card"]), ("invoice", card)
        )
        self.assertEqual(item["invoice"]["month"], "2026-03")
        response = self.apply(content)
        self.assertEqual(response.status_code, 201, response.data)
        payment = Transaction.objects.get(type="transfer")
        self.assertEqual(payment.invoice_month, date(2026, 3, 1))
        self.assertEqual(self.balance(), "700.00")
        self.assertEqual(self.lines_of(content)[0]["status"], "imported")

    def test_invoice_paid_in_the_app_is_matched_instead(self):
        card = self.card()
        self.transaction("expense", "300.00", account=Account.objects.get(pk=card))
        self.client.post(
            reverse("account-invoice-pay", args=[card, "2026-03"]),
            {
                "account": self.checking.pk,
                "payment_date": local(2026, 4, 5).isoformat(),
            },
        )
        [item] = self.lines_of(statement(line("-300.00", day="20260406")))
        self.assertEqual(item["status"], "match")
        self.assertIsNone(item["invoice"])

    def test_partial_value_does_not_pay_the_invoice(self):
        card = self.card()
        self.transaction("expense", "300.00", account=Account.objects.get(pk=card))
        content = statement(line("-100.00", day="20260405"))
        self.assertEqual(self.lines_of(content)[0]["suggested_action"], "create")
        response = self.apply(content, action="invoice", card=card, month="2026-03")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Transaction.objects.filter(type="transfer").exists())

    def test_server_rechecks_the_chosen_entry(self):
        other_amount = self.transaction("expense", "99.00")
        incoming = self.transaction("income", "45.90")
        foreign = self.transaction(
            "expense", "45.90", user=self.other_user, account=self.other_account
        )
        content = statement(line("-45.90"))
        for target in (other_amount, incoming, foreign):
            response = self.apply(
                content, action="match", transaction=target.pk, category=None
            )
            self.assertEqual(response.status_code, 400, target)
        self.assertFalse(Transaction.objects.exclude(external_id="").exists())

    def test_one_entry_cannot_absorb_two_lines(self):
        typed = self.transaction("expense", "45.90")
        response = self.apply(
            statement(line("-45.90"), line("-45.90", fitid="b")),
            action="match",
            transaction=typed.pk,
            category=None,
        )
        self.assertEqual(response.status_code, 400)
        typed.refresh_from_db()
        self.assertEqual(typed.external_id, "")

    def test_counterpart_must_be_another_own_account(self):
        card = self.card()
        content = statement(line("-10.00"))
        for pk in (self.checking.pk, self.other_account.pk, card):
            response = self.apply(
                content, action="transfer", counterpart=pk, category=None
            )
            self.assertEqual(response.status_code, 400, pk)
        self.assertFalse(Transaction.objects.exists())


def csv_file(*rows, delimiter=";"):
    return "\n".join(delimiter.join(row) for row in rows).encode()


class CSVParserTests(SimpleTestCase):
    def parsed(self, content, columns=None):
        return [
            (item.date, str(item.amount), item.description)
            for item in tabular.parse(content, columns)
        ]

    def test_brazilian_format_with_semicolon(self):
        content = csv_file(
            ("Data", "Histórico", "Valor (R$)"),
            ("10/03/2026", "Mercado", "-1.234,56"),
            ("11/03/26", "Depósito", "100,00"),
        )
        self.assertEqual(
            self.parsed(content),
            [
                (date(2026, 3, 10), "-1234.56", "Mercado"),
                (date(2026, 3, 11), "100.00", "Depósito"),
            ],
        )

    def test_english_headers_with_comma_and_quotes(self):
        content = b'date,title,amount\n2026-03-10,"Loja, Centro",45.90\n'
        self.assertEqual(
            self.parsed(content), [(date(2026, 3, 10), "45.90", "Loja, Centro")]
        )

    def test_credit_and_debit_columns_preamble_and_footer(self):
        content = csv_file(
            ("Extrato da conta", "", "", ""),
            ("Data", "Descrição", "Crédito", "Débito"),
            ("10/03/2026", "Venda", "50,00", ""),
            ("11/03/2026", "Conta", "", "-20,00"),
            ("", "Saldo final", "30,00", ""),
        )
        self.assertEqual([row[1] for row in self.parsed(content)], ["50.00", "-20.00"])

    def test_uses_the_bank_identifier_when_present(self):
        content = csv_file(
            ("Data", "Valor", "Identificador", "Descrição"),
            ("10/03/2026", "-5,00", "abc-1", "Café"),
        )
        self.assertEqual(tabular.parse(content)[0].external_id, "abc-1:20260310:-5.00")

    def test_unknown_columns_can_be_indicated(self):
        content = csv_file(("Quando", "Quanto", "Onde"), ("10/03/2026", "-5,00", "Bar"))
        with self.assertRaises(tabular.UnknownColumns) as raised:
            tabular.parse(content)
        self.assertEqual(raised.exception.columns, ["Quando", "Quanto", "Onde"])
        columns = {"date": "Quando", "amount": "Quanto", "description": "Onde"}
        self.assertEqual(self.parsed(content, columns)[0][2], "Bar")

    def test_rejects_pdf_binary_and_bad_values(self):
        for content in (b"%PDF-1.7", b"a\x00b", b"", b"nada"):
            with self.assertRaises(common.ParseError):
                tabular.parse(content)
        content = csv_file(("Data", "Valor", "Descrição"), ("31/02/2026", "1", "x"))
        with self.assertRaisesMessage(
            common.ParseError, common.BAD_LINE.format(number=1)
        ):
            tabular.parse(content)


def card_statement(*lines):
    return statement(*lines).replace(b"STMTRS>", b"CCSTMTRS>")


class CardImportTests(ImportTestCase):
    def setUp(self):
        super().setUp()
        self.card = Account.objects.create(
            user=self.user,
            name="Visa",
            type=Account.Type.CREDIT_CARD,
            credit_limit="100.00",
            closing_day=25,
            due_day=5,
        )

    def read(self, content, account=None, **extra):
        return self.client.post(
            PREVIEW,
            {
                "account": (account or self.card).pk,
                "file": SimpleUploadedFile("fatura", content),
                **extra,
            },
            format="multipart",
        )

    def send(self, item, invoice_month=None, **changes):
        data = {
            key: item[key]
            for key in ("external_id", "date", "amount", "type", "description")
        }
        data.update(changes)
        body = {"account": self.card.pk, "lines": [data]}
        if invoice_month:
            body["invoice_month"] = invoice_month
        return self.client.post(IMPORT, body)

    def test_purchase_goes_to_the_invoice_by_date_even_above_the_limit(self):
        [item] = self.read(card_statement(line("-250.00"))).data["lines"]
        self.assertEqual(self.send(item).status_code, 201)
        purchase = Transaction.objects.get()
        self.assertEqual(
            (purchase.type, purchase.account, purchase.invoice_month),
            ("expense", self.card, date(2026, 3, 1)),
        )

    def test_chosen_invoice_overrides_the_date(self):
        [item] = self.read(card_statement(line("-10.00"))).data["lines"]
        self.send(item, invoice_month="2026-05")
        self.assertEqual(Transaction.objects.get().invoice_month, date(2026, 5, 1))

    def test_inverted_file_keeps_the_same_identifier(self):
        content = card_statement(line("10.00"))
        [straight] = self.read(content).data["lines"]
        [inverted] = self.read(content, invert=True).data["lines"]
        self.assertEqual((straight["type"], inverted["type"]), ("income", "expense"))
        self.assertEqual(straight["external_id"], inverted["external_id"])

    def test_installment_is_settled_by_invoice_without_moving_its_date(self):
        self.card.credit_limit = "1000.00"
        self.card.save()
        self.client.post(
            reverse("installment-list-create"),
            {
                "account": self.card.pk,
                "description": "TV",
                "total_amount": "300.00",
                "installment_count": 3,
                "first_due_date": "2026-01-10",
            },
        )
        first, _, third = Transaction.objects.order_by("installment_number")
        # Sem a fatura, o "3/3" da descrição não deixa conciliar com a parcela 1.
        content = card_statement(line("-100.00", day="20260110", memo="TV 3/3"))
        [item] = self.read(content).data["lines"]
        self.assertNotEqual((item["match"] or {}).get("id"), first.pk)
        # O extrato traz a parcela 3 com a data da compra original.
        content = card_statement(line("-100.00", day="20260110", memo="TV 3/3"))
        [item] = self.read(content, invoice_month="2026-03").data["lines"]
        self.assertEqual((item["status"], item["match"]["id"]), ("match", third.pk))
        response = self.send(
            item, invoice_month="2026-03", action="match", transaction=third.pk
        )
        self.assertEqual(response.status_code, 201, response.data)
        matched = Transaction.objects.get(pk=third.pk)
        self.assertEqual(
            (matched.status, matched.invoice_month, matched.transaction_date),
            ("paid", third.invoice_month, third.transaction_date),
        )

    def test_credit_needs_a_choice_and_can_refund_a_purchase(self):
        purchase = self.transaction(
            "expense", "80.00", account=self.card, description="Loja Azul"
        )
        content = card_statement(
            line("30.00", day="20260312", fitid="r", memo="Estorno Loja Azul")
        )
        [item] = self.read(content).data["lines"]
        self.assertEqual(item["suggested_action"], "refund")
        self.assertEqual(item["refunds"][0]["id"], purchase.pk)
        self.assertEqual(self.send(item).status_code, 400)  # criar receita
        response = self.send(item, action="refund", transaction=purchase.pk)
        self.assertEqual(response.status_code, 201, response.data)
        refund = Transaction.objects.get(type="refund")
        self.assertEqual(
            (refund.refund_of, refund.amount, refund.account),
            (purchase, Decimal("30.00"), self.card),
        )
        self.assertEqual(self.read(content).data["lines"][0]["status"], "imported")

    def test_payment_seen_on_the_card_pays_the_invoice_once(self):
        self.transaction("expense", "80.00", account=self.card)
        content = card_statement(line("80.00", day="20260405", memo="Pagamento"))
        [item] = self.read(content).data["lines"]
        self.assertIsNone(item["suggested_action"])
        response = self.send(item, action="transfer", counterpart=self.checking.pk)
        self.assertEqual(response.status_code, 201, response.data)
        payment = Transaction.objects.get(type="transfer")
        self.assertEqual(payment.invoice_month, date(2026, 3, 1))
        self.assertEqual(self.read(content).data["lines"][0]["status"], "imported")
        # No extrato da conta, o mesmo pagamento é reconhecido.
        out = self.read(
            statement(line("-80.00", day="20260405", fitid="c")), self.checking
        )
        self.assertEqual(out.data["lines"][0]["status"], "match")

    def test_file_and_account_must_be_of_the_same_kind(self):
        self.assertIn("account", self.read(statement(line("-1.00"))).data)
        response = self.read(card_statement(line("-1.00")), self.checking)
        self.assertIn("account", response.data)
        response = self.read(
            statement(line("-1.00")), self.checking, invoice_month="2026-03"
        )
        self.assertIn("invoice_month", response.data)


class CSVImportTests(ImportTestCase):
    content = csv_file(
        ("Data", "Valor", "Descrição"), ("10/03/2026", "-45,90", "Mercado Central")
    )

    def test_imports_and_does_not_repeat(self):
        self.assertEqual(self.confirm(self.lines_of(self.content)).status_code, 201)
        self.assertEqual(self.lines_of(self.content)[0]["status"], "imported")

    def test_same_period_in_another_format_is_flagged(self):
        self.confirm(self.lines_of(statement(line("-45.90"))))
        [item] = self.lines_of(self.content)
        self.assertEqual(item["status"], "possible_duplicate")

    def test_unknown_columns_are_listed_and_accepted_when_indicated(self):
        content = csv_file(("Quando", "Quanto", "Onde"), ("10/03/2026", "-5,00", "Bar"))
        response = self.preview(content)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            [str(name) for name in response.data["columns"]],
            ["Quando", "Quanto", "Onde"],
        )
        response = self.client.post(
            PREVIEW,
            {
                "account": self.checking.pk,
                "file": SimpleUploadedFile("e.csv", content),
                "date_column": "Quando",
                "amount_column": "Quanto",
                "description_column": "Onde",
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 200, response.data)
