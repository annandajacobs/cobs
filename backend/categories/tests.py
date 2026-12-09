from django.urls import reverse

from config.testing import FinanceTestCase


class CategoryAPITests(FinanceTestCase):
    url = reverse("category-list-create")

    def detail(self, category):
        return reverse("category-detail", args=[category.pk])

    def test_list_and_create(self):
        response = self.client.post(
            self.url, {"name": "Lazer", "type": "expense", "color": "#FF8800"}
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["is_active"])
        names = [row["name"] for row in self.client.get(self.url).data]
        self.assertEqual(names, ["Alimentação", "Lazer", "Salário"])

    def test_rejects_duplicate_and_invalid_color(self):
        for data in (
            {"name": "alimentação", "type": "expense"},
            {"name": "Lazer", "type": "expense", "color": "azul"},
        ):
            self.assertEqual(self.client.post(self.url, data).status_code, 400)

    def test_type_is_frozen_once_used(self):
        self.transaction("expense", "1.00", category=self.food)
        response = self.client.patch(self.detail(self.food), {"type": "income"})
        self.assertEqual(response.status_code, 400)

    def test_only_unused_categories_can_be_deleted(self):
        self.transaction("expense", "1.00", category=self.food)
        self.assertEqual(self.client.delete(self.detail(self.food)).status_code, 400)
        self.assertEqual(self.client.delete(self.detail(self.salary)).status_code, 204)

    def test_other_users_category_is_invisible(self):
        response = self.client.get(self.detail(self.other_category))
        self.assertEqual(response.status_code, 404)
