from datetime import date
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from config.testing import FinanceTestCase, local
from transactions.models import Transaction

from . import ofx

PREVIEW = reverse("ofx-preview")
IMPORT = reverse("ofx-import")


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
            (b"<OFX><CCSTMTRS></CCSTMTRS></OFX>", ofx.CREDIT_CARD),
            (b"<OFX><STMTRS></STMTRS><STMTRS></STMTRS></OFX>", ofx.MANY_ACCOUNTS),
            (statement(), ofx.EMPTY),
            (statement(line("abc")), ofx.BAD_LINE.format(number=1)),
            (statement(line("-1.00", day="20261340")), ofx.BAD_LINE.format(number=1)),
            (statement(line("NaN")), ofx.BAD_LINE.format(number=1)),
        ):
            with self.assertRaisesMessage(ofx.OFXError, message):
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
        self.assertEqual(
            [item["status"] for item in lines], ["possible_duplicate", "new"]
        )

    def test_flags_transfers_in_both_directions(self):
        self.transaction("transfer", "30.00", destination_account=self.savings)
        out = self.lines_of(statement(line("-30.00")))
        into = self.lines_of(statement(line("30.00")), self.savings)
        self.assertEqual(out[0]["status"], "possible_duplicate")
        self.assertEqual(into[0]["status"], "possible_duplicate")

    def test_other_day_or_direction_is_not_a_duplicate(self):
        self.transaction("expense", "45.90", transaction_date=local(2026, 3, 9))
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
        self.assertEqual(response.data, {"created": 2, "skipped": 0})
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
        self.assertEqual(self.confirm(lines).data, {"created": 0, "skipped": 2})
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
