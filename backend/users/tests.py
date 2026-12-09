from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from config.testing import PASSWORD, make_user

from .models import User


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def csrf(self):
        self.client.get(reverse("auth-csrf"))
        return {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def post(self, name, data=None):
        return self.client.post(reverse(name), data, format="json", **self.csrf())

    def test_register_logs_in_and_hashes_password(self):
        response = self.post(
            "auth-register",
            {"email": "Nova@Example.com", "password": PASSWORD, "first_name": "Nova"},
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("password", response.data)
        user = User.objects.get()
        self.assertEqual(user.email, "nova@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(self.client.get(reverse("auth-me")).data["id"], user.pk)

    def test_register_rejects_weak_password_and_duplicate_email(self):
        make_user("ana@example.com")
        for data, field in (
            ({"email": "nova@example.com", "password": "123"}, "password"),
            ({"email": "ANA@example.com", "password": PASSWORD}, "email"),
        ):
            response = self.post("auth-register", data)
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.data)

    def test_login_and_logout(self):
        make_user("ana@example.com")
        wrong = self.post(
            "auth-login", {"email": "ana@example.com", "password": "errada"}
        )
        self.assertEqual(wrong.status_code, 400)

        response = self.post(
            "auth-login", {"email": "ANA@example.com", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.post("auth-logout").status_code, 204)
        self.assertEqual(self.client.get(reverse("auth-me")).status_code, 401)

    def test_anonymous_writes_require_csrf(self):
        for name in ("auth-login", "auth-register"):
            response = self.client.post(reverse(name), {}, format="json")
            self.assertEqual(response.status_code, 403)

    def test_login_is_rate_limited(self):
        data = {"email": "x@example.com", "password": "errada"}
        statuses = [self.post("auth-login", data).status_code for _ in range(11)]
        self.assertEqual(statuses[-1], 429)

    def test_update_profile(self):
        make_user("beto@example.com")
        self.client.force_authenticate(make_user("ana@example.com"))
        url = reverse("auth-me")
        taken = self.client.patch(url, {"email": "beto@example.com"})
        self.assertEqual(taken.status_code, 400)
        # Recarrega o usuário, como uma nova requisição faria.
        self.client.force_authenticate(User.objects.get(email="ana@example.com"))
        response = self.client.patch(url, {"first_name": "Ana"})
        self.assertEqual(response.data["first_name"], "Ana")

    def test_change_password(self):
        user = make_user("ana@example.com")
        self.client.login(username=user.username, password=PASSWORD)
        new = "outra-senha-forte-77"
        wrong = self.post(
            "auth-password", {"current_password": "x", "new_password": new}
        )
        self.assertEqual(wrong.status_code, 400)

        response = self.post(
            "auth-password", {"current_password": PASSWORD, "new_password": new}
        )
        self.assertEqual(response.status_code, 204)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        # A sessão atual continua válida.
        self.assertEqual(self.client.get(reverse("auth-me")).status_code, 200)
