"""Regras de escrita de metas e aportes, independentes da camada HTTP.

Aportes não movimentam dinheiro: reservam parte do saldo da conta da meta (já
contado no patrimônio). Por isso nenhum aporte cria ou altera movimentações, e
a reserva é limitada ao dinheiro real:

- um aporte só usa o saldo *livre* da conta (saldo atual menos o que já está
  reservado para outras metas não canceladas);
- reativar uma meta cancelada ou mudar a conta dela exige saldo livre para o
  valor acumulado;
- se depois o saldo cair (uma despesa paga com dinheiro reservado), a reserva
  fica descoberta e isso é informado, sem apagar o histórico da meta.

Opcionalmente, um aporte aponta para a movimentação que o originou (por
exemplo, uma transferência para a poupança), e cada movimentação comprova no
máximo um aporte.

As operações bloqueiam a linha da meta e depois a da conta (sempre nessa
ordem), então requisições simultâneas não reservam o mesmo dinheiro duas vezes
nem resgatam mais do que o acumulado.
"""

from django.core.exceptions import ValidationError
from django.db import transaction as db

from accounts.models import Account
from accounts.selectors import accounts_for
from config import integrity
from transactions.models import Transaction

from . import selectors
from .models import Goal, GoalContribution

Status = Goal.Status


def _refresh_status(goal, total):
    """Conclui a meta ao atingir o valor desejado e a reabre se cair abaixo."""
    if goal.status == Status.CANCELLED:
        return
    reached = total >= goal.target_amount
    new_status = Status.ACHIEVED if reached else Status.ACTIVE
    if new_status != goal.status:
        goal.status = new_status
        goal.save(update_fields=["status", "updated_at"])


ACCOUNT_REQUIRED = "Escolha a conta onde o dinheiro da meta fica guardado."


def _ensure_free(account, amount, field="amount"):
    """Bloqueia a conta e confere se há saldo livre para reservar `amount`."""
    Account.objects.select_for_update().filter(pk=account.pk).first()
    free = accounts_for(account.user).get(pk=account.pk).available_balance
    if amount > free:
        shown = f"{max(free, 0):.2f}".replace(".", ",")
        raise ValidationError(
            {field: f"Saldo livre insuficiente em {account.name}: R$ {shown}."}
        )


def _check_account(goal, newly_assigned):
    if goal.account_id is None:
        raise ValidationError({"account": ACCOUNT_REQUIRED})
    if newly_assigned and not goal.account.is_active:
        raise ValidationError({"account": "Não é possível utilizar uma conta inativa."})
    if newly_assigned and goal.account.is_card:
        raise ValidationError(
            {"account": "Cartões de crédito não guardam dinheiro de metas."}
        )


def create_goal(*, user, **data):
    goal = Goal(user=user, **data)
    goal.status = Status.ACTIVE
    goal.full_clean()
    _check_account(goal, newly_assigned=True)
    return integrity.save(goal, validate=goal.full_clean)


def update_goal(*, goal, **changes):
    """Altera os dados; a situação só muda manualmente para cancelar/reativar."""
    with db.atomic():
        goal = Goal.objects.select_for_update().get(pk=goal.pk)
        new_status = changes.pop("status", goal.status)
        if new_status == Status.ACHIEVED and goal.status != Status.ACHIEVED:
            raise ValidationError(
                {"status": "A meta é concluída automaticamente ao atingir o valor."}
            )
        was_cancelled = goal.status == Status.CANCELLED
        account_changed = "account" in changes and changes["account"] != goal.account
        for field, value in changes.items():
            setattr(goal, field, value)
        if new_status == Status.CANCELLED:
            goal.status = Status.CANCELLED
        elif was_cancelled:
            goal.status = Status.ACTIVE  # reativação; recalculada abaixo
        goal.full_clean()
        _check_account(goal, newly_assigned=account_changed)

        # A reserva passa a contar (ou muda de conta): precisa de saldo livre.
        total = selectors.accumulated(goal)
        reserving = goal.status != Status.CANCELLED and (
            account_changed or was_cancelled
        )
        if reserving and total > 0:
            _ensure_free(
                goal.account, total, field="account" if account_changed else "status"
            )
        integrity.save(goal, validate=goal.full_clean)
        _refresh_status(goal, total)
    return goal


def delete_goal(*, goal):
    goal.delete()


def _check_transaction(goal, amount, transaction):
    if transaction.user_id != goal.user_id:
        raise ValidationError(
            {"transaction": "Esta movimentação não pertence ao usuário."}
        )
    if transaction.status not in Transaction.EFFECTIVE_STATUSES:
        raise ValidationError(
            {
                "transaction": (
                    "Movimentações canceladas ou estornadas não comprovam aportes."
                )
            }
        )
    if abs(amount) > transaction.amount:
        raise ValidationError(
            {"amount": "O aporte não pode ser maior que o valor da movimentação."}
        )
    if GoalContribution.objects.filter(transaction=transaction).exists():
        raise ValidationError(
            {"transaction": "Esta movimentação já está vinculada a outro aporte."}
        )


def add_contribution(*, goal, amount, date, note="", transaction=None):
    with db.atomic():
        goal = Goal.objects.select_for_update().get(pk=goal.pk)
        if goal.status == Status.CANCELLED:
            raise ValidationError("Metas canceladas não recebem aportes.")
        if goal.account_id is None:
            raise ValidationError({"account": ACCOUNT_REQUIRED})
        total = selectors.accumulated(goal) + amount
        if total < 0:
            raise ValidationError({"amount": "O resgate excede o valor acumulado."})
        if amount > 0:
            _ensure_free(goal.account, amount)
        contribution = GoalContribution(
            goal=goal, amount=amount, date=date, note=note, transaction=transaction
        )
        contribution.full_clean(validate_constraints=False)
        if transaction is not None:
            _check_transaction(goal, amount, transaction)

        def validate():
            # Conflito de unicidade só ocorre na movimentação vinculada.
            raise ValidationError(
                {"transaction": "Esta movimentação já está vinculada a outro aporte."}
            )

        integrity.save(contribution, validate=validate)
        _refresh_status(goal, total)
    return contribution


def delete_contribution(*, contribution):
    with db.atomic():
        goal = Goal.objects.select_for_update().get(pk=contribution.goal_id)
        total = selectors.accumulated(goal) - contribution.amount
        if total < 0:
            raise ValidationError(
                "Excluir este aporte deixaria a meta com saldo negativo. "
                "Exclua antes os resgates posteriores."
            )
        # Desfazer um resgate volta a reservar o valor.
        if contribution.amount < 0 and goal.status != Status.CANCELLED and goal.account:
            _ensure_free(goal.account, -contribution.amount)
        contribution.delete()
        _refresh_status(goal, total)
