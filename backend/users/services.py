"""Cadastro, autenticação e manutenção de usuários."""

import uuid

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from config import integrity

from .models import User


def _validate_new_password(password, user, field):
    try:
        validate_password(password, user=user)
    except ValidationError as error:
        raise ValidationError({field: error.messages}) from error


def register_user(*, email, password, first_name="", last_name=""):
    # O login é por e-mail; o username é apenas um identificador interno.
    user = User(
        username=uuid.uuid4().hex,
        email=email.strip().lower(),
        first_name=first_name,
        last_name=last_name,
    )
    _validate_new_password(password, user, "password")
    user.set_password(password)
    user.full_clean()
    return integrity.save(user, validate=user.full_clean)


def authenticate_by_email(*, request, email, password):
    user = User.objects.filter(email__iexact=email.strip()).first()
    # Chama authenticate mesmo sem usuário, para o tempo de resposta não revelar
    # quais e-mails estão cadastrados.
    username = user.username if user else uuid.uuid4().hex
    return authenticate(request, username=username, password=password)


def update_profile(*, user, **changes):
    if "email" in changes:
        changes["email"] = changes["email"].strip().lower()
    for field, value in changes.items():
        setattr(user, field, value)

    def validate():
        user.full_clean(exclude=["password"])

    validate()
    return integrity.save(user, validate=validate, update_fields=list(changes) or None)


def change_password(*, user, current_password, new_password):
    if not user.check_password(current_password):
        raise ValidationError({"current_password": "Senha atual incorreta."})
    _validate_new_password(new_password, user, "new_password")
    user.set_password(new_password)
    user.save(update_fields=["password"])
