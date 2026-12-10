"""Regras de recorrência e geração das ocorrências.

A regra descreve a série; as ocorrências são movimentações comuns, criadas por
`transactions.services` (as mesmas validações da API). Princípios:

- Ocorrências nascem sempre *pendentes*: a regra prevê o lançamento, mas só o
  usuário confirma que o dinheiro se moveu (botão "Realizar").
- São geradas até `HORIZON_DAYS` dias à frente, para que entrem no saldo
  previsto e no valor comprometido dos orçamentos.
- Sem duplicidade: a geração bloqueia a linha da regra (`select_for_update`),
  avança `next_occurrence` na mesma transação do banco e há uma constraint
  única (regra, data da ocorrência). Ocorrências excluídas ou canceladas não
  são recriadas, porque a regra já avançou além delas.
- Pausar interrompe a geração. Ao retomar, as datas que caíram durante a
  pausa são puladas (nada é lançado retroativamente).
- Alterar a regra afeta apenas as próximas ocorrências; as já geradas são
  movimentações independentes e podem ser editadas uma a uma.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction as db
from django.utils import timezone

from config import schedule
from transactions import services as transactions
from transactions.models import Transaction

from .models import RecurringTransaction

HORIZON_DAYS = 30
# Evita gerar centenas de lançamentos retroativos de uma só vez.
MAX_PAST_DAYS = 366
Status = RecurringTransaction.Status

# Campos da regra que são copiados para cada ocorrência.
TEMPLATE_FIELDS = [
    "account",
    "destination_account",
    "category",
    "type",
    "description",
    "amount",
]
# Frequência e data inicial definem a série e não mudam depois de criada.
EDITABLE_FIELDS = [*TEMPLATE_FIELDS, "end_date"]


def horizon():
    return timezone.localdate() + timedelta(days=HORIZON_DAYS)


def _validate(rule):
    """Valida a regra com as mesmas regras de uma movimentação."""
    rule.full_clean(exclude=["next_occurrence"], validate_constraints=False)
    sample = Transaction(
        user=rule.user,
        transaction_date=schedule.local_noon(rule.start_date),
        **{field: getattr(rule, field) for field in TEMPLATE_FIELDS},
    )
    sample.full_clean(validate_constraints=False)
    inactive = {
        field: message
        for field, message in transactions._INACTIVE_MESSAGES.items()
        if getattr(rule, field) is not None and not getattr(rule, field).is_active
    }
    if inactive:
        raise ValidationError(inactive)


def _refresh_status(rule):
    if rule.status == Status.PAUSED:
        return
    finished = rule.end_date is not None and rule.next_occurrence > rule.end_date
    rule.status = Status.FINISHED if finished else Status.ACTIVE


def generate(rule, until=None):
    """Gera as ocorrências devidas até `until` e devolve as criadas."""
    until = until or horizon()
    created = []
    with db.atomic():
        rule = (
            RecurringTransaction.objects.select_for_update(of=("self",))
            .select_related("user", "account", "destination_account", "category")
            .get(pk=rule.pk)
        )
        if rule.status != Status.ACTIVE:
            return created
        last_day = min(until, rule.end_date) if rule.end_date else until
        day = rule.next_occurrence
        while day <= last_day:
            created.append(
                transactions.create_transaction(
                    user=rule.user,
                    status=Transaction.Status.PENDING,
                    transaction_date=schedule.local_noon(day),
                    recurrence=rule,
                    occurrence_date=day,
                    **{field: getattr(rule, field) for field in TEMPLATE_FIELDS},
                )
            )
            day = schedule.first_occurrence_from(
                rule.start_date, rule.frequency, day + timedelta(days=1)
            )
        rule.next_occurrence = day
        _refresh_status(rule)
        rule.save(update_fields=["next_occurrence", "status", "updated_at"])
    return created


def generate_for_user(user, until=None):
    """Gera as ocorrências de todas as regras ativas do usuário.

    Uma regra inválida (ex.: conta desativada) não impede as demais; ela é
    informada em `failed` e tentada de novo na próxima execução.
    """
    result = {"created": 0, "failed": []}
    rules = RecurringTransaction.objects.filter(user=user, status=Status.ACTIVE)
    for rule in rules:
        try:
            result["created"] += len(generate(rule, until))
        except ValidationError as error:
            result["failed"].append(
                {
                    "id": rule.pk,
                    "description": rule.description,
                    "errors": error.messages,
                }
            )
    return result


def create_recurrence(*, user, **data):
    rule = RecurringTransaction(user=user, **data)
    if rule.start_date and rule.start_date < timezone.localdate() - timedelta(
        days=MAX_PAST_DAYS
    ):
        raise ValidationError(
            {
                "start_date": (
                    "A data inicial deve estar no último ano. "
                    "Lançamentos mais antigos devem ser registrados como movimentações."
                )
            }
        )
    rule.next_occurrence = rule.start_date
    rule.status = Status.ACTIVE
    _validate(rule)
    _refresh_status(rule)
    with db.atomic():
        rule.save()
        generate(rule)
    rule.refresh_from_db()
    return rule


def update_recurrence(*, rule, **changes):
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValidationError(
            {
                field: "Não pode ser alterado; crie uma nova recorrência."
                for field in unknown
            }
        )
    with db.atomic():
        rule = RecurringTransaction.objects.select_for_update().get(pk=rule.pk)
        for field, value in changes.items():
            setattr(rule, field, value)
        _validate(rule)
        _refresh_status(rule)
        rule.save()
        generate(rule)  # ex.: data final prorrogada
    rule.refresh_from_db()
    return rule


def pause_recurrence(*, rule):
    with db.atomic():
        rule = RecurringTransaction.objects.select_for_update().get(pk=rule.pk)
        if rule.status != Status.ACTIVE:
            raise ValidationError("Apenas recorrências ativas podem ser pausadas.")
        rule.status = Status.PAUSED
        rule.save(update_fields=["status", "updated_at"])
    return rule


def resume_recurrence(*, rule):
    with db.atomic():
        rule = RecurringTransaction.objects.select_for_update().get(pk=rule.pk)
        if rule.status != Status.PAUSED:
            raise ValidationError("Apenas recorrências pausadas podem ser retomadas.")
        # Pula as datas que caíram durante a pausa.
        rule.next_occurrence = max(
            rule.next_occurrence,
            schedule.first_occurrence_from(
                rule.start_date, rule.frequency, timezone.localdate()
            ),
        )
        rule.status = Status.ACTIVE
        _refresh_status(rule)
        rule.save(update_fields=["next_occurrence", "status", "updated_at"])
        generate(rule)
    rule.refresh_from_db()
    return rule


def delete_recurrence(*, rule):
    """Remove a regra e as ocorrências futuras ainda pendentes.

    Ocorrências passadas ou já confirmadas permanecem como movimentações
    comuns (o vínculo com a regra é desfeito).
    """
    with db.atomic():
        rule.occurrences.filter(
            status=Transaction.Status.PENDING,
            occurrence_date__gte=timezone.localdate(),
        ).delete()
        rule.delete()
