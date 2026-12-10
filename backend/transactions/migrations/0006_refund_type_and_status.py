from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("transactions", "0005_split_refunded_status")]

    operations = [
        migrations.AlterField(
            model_name="transaction",
            name="status",
            field=models.CharField(
                choices=[
                    ("paid", "Realizada"),
                    ("pending", "Pendente"),
                    ("cancelled", "Cancelada"),
                ],
                default="paid",
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="transaction",
            name="type",
            field=models.CharField(
                choices=[
                    ("income", "Receita"),
                    ("expense", "Despesa"),
                    ("transfer", "Transferência"),
                    ("refund", "Estorno"),
                ],
                max_length=10,
                verbose_name="tipo",
            ),
        ),
        migrations.AddConstraint(
            model_name="transaction",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("refund_of__isnull", False), ("type", "refund")),
                    models.Q(
                        models.Q(("type", "refund"), _negated=True),
                        ("refund_of__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="transaction_refund_matches_type",
            ),
        ),
    ]
