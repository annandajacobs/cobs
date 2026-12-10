"""Gravação com tratamento de conflitos de integridade do banco.

A validação dos services (`full_clean`) detecta duplicidades e referências
inválidas, mas entre validar e gravar outra requisição pode mudar os dados.
Nessa janela, só as constraints do PostgreSQL protegem a consistência, e a
violação chega como `IntegrityError`.

Aqui, apenas conflitos previsíveis viram `ValidationError` (resposta 400, igual
à de uma requisição sem concorrência):

- unicidade: a validação é refeita e agora enxerga o registro concorrente,
  produzindo a mesma mensagem de sempre;
- chave estrangeira: um registro referenciado foi removido ou passou a ser usado.

Qualquer outra violação (como uma CheckConstraint) é um defeito e continua
sendo propagada, sem ser mascarada.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import RestrictedError

UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"

RELATED_CHANGED = (
    "Um registro relacionado foi alterado ou removido. "
    "Atualize a página e tente novamente."
)


def _sqlstate(error):
    return getattr(error.__cause__, "sqlstate", None)


def save(instance, *, validate, **save_kwargs):
    """Grava `instance`; `validate` deve repetir a validação feita antes."""
    try:
        # Bloco atômico próprio: o banco volta a um estado utilizável após a
        # falha, e chaves estrangeiras adiadas são verificadas aqui dentro.
        with transaction.atomic():
            instance.save(**save_kwargs)
    except IntegrityError as error:
        state = _sqlstate(error)
        if state == UNIQUE_VIOLATION:
            validate()  # levanta ValidationError com a mensagem do conflito
        elif state == FOREIGN_KEY_VIOLATION:
            raise ValidationError(RELATED_CHANGED) from error
        raise
    return instance


def delete(instance, *, in_use_message):
    """Exclui `instance`, recusando se outro registro passou a referenciá-lo."""
    try:
        with transaction.atomic():
            instance.delete()
    except IntegrityError as error:
        # RestrictedError: detectado pelo Django; 23503: detectado pelo banco.
        if isinstance(error, RestrictedError) or _sqlstate(error) == (
            FOREIGN_KEY_VIOLATION
        ):
            raise ValidationError(in_use_message) from error
        raise
