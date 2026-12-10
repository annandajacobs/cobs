from django.db import migrations


def split_refunds(apps, schema_editor):
    """Converte a antiga situação "estornada" em estornos próprios.

    A movimentação original volta a ser realizada (o mês dela fica como
    aconteceu) e o estorno integral entra na data em que foi registrado.
    Receitas estornadas viram uma despesa de mesmo valor, sem categoria.
    """
    Transaction = apps.get_model("transactions", "Transaction")
    for original in Transaction.objects.filter(status="refunded"):
        is_expense = original.type == "expense"
        Transaction.objects.create(
            user_id=original.user_id,
            account_id=original.account_id,
            category_id=original.category_id if is_expense else None,
            type="refund" if is_expense else "expense",
            refund_of=original if is_expense else None,
            description=f"Estorno: {original.description}"[:200],
            amount=original.amount,
            transaction_date=original.updated_at,
            status="paid",
        )
        original.status = "paid"
        original.save(update_fields=["status"])


def merge_refunds(apps, schema_editor):
    """Reverte: estornos integrais voltam a ser a situação "estornada"."""
    Transaction = apps.get_model("transactions", "Transaction")
    for refund in Transaction.objects.filter(type="refund").select_related("refund_of"):
        original = refund.refund_of
        if refund.amount == original.amount and refund.status == "paid":
            original.status = "refunded"
            original.save(update_fields=["status"])
        refund.delete()


class Migration(migrations.Migration):
    """Conversão de dados isolada: o PostgreSQL não altera a tabela na mesma
    transação em que há verificações de chave estrangeira pendentes."""

    dependencies = [("transactions", "0004_refunds")]

    operations = [migrations.RunPython(split_refunds, merge_refunds)]
