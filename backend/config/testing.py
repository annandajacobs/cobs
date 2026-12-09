"""Cenário compartilhado pelos testes da API."""

from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Account
from categories.models import Category
from transactions.services import create_transaction

PASSWORD = "uma-senha-bem-segura-42"


def local(year, month, day, hour=12, minute=0):
    return timezone.make_aware(datetime(year, month, day, hour, minute))


def make_user(email):
    return get_user_model().objects.create_user(
        username=email.split("@")[0], email=email, password=PASSWORD
    )


class FinanceTestCase(APITestCase):
    """Dois usuários com dados próprios; o cliente autentica como o primeiro."""

    def setUp(self):
        cache.clear()  # zera o limite de tentativas de autenticação
        self.user = make_user("ana@example.com")
        self.other_user = make_user("beto@example.com")
        self.checking = Account.objects.create(
            user=self.user,
            name="Corrente",
            type=Account.Type.CHECKING,
            initial_balance="1000.00",
        )
        self.savings = Account.objects.create(
            user=self.user, name="Poupança", type=Account.Type.SAVINGS
        )
        self.other_account = Account.objects.create(
            user=self.other_user, name="Alheia", type=Account.Type.CHECKING
        )
        self.salary = Category.objects.create(
            user=self.user, name="Salário", type=Category.Type.INCOME
        )
        self.food = Category.objects.create(
            user=self.user, name="Alimentação", type=Category.Type.EXPENSE
        )
        self.other_category = Category.objects.create(
            user=self.other_user, name="Alheia", type=Category.Type.EXPENSE
        )
        self.client.force_authenticate(user=self.user)

    def transaction(self, type, amount, *, user=None, account=None, **extra):
        data = {
            "account": account or self.checking,
            "type": type,
            "amount": amount,
            "description": f"{type} {amount}",
            "transaction_date": local(2026, 3, 10),
        }
        data.update(extra)
        return create_transaction(user=user or self.user, **data)
