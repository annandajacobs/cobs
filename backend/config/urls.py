from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from config import schema  # noqa: F401  (registra a extensão de autenticação)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("users.urls")),
    path("api/accounts/", include("accounts.urls")),
    path("api/categories/", include("categories.urls")),
    path("api/transactions/", include("transactions.urls")),
    path("api/dashboard/", include("reports.urls")),
    path("api/budgets/", include("budgets.urls")),
    path("api/goals/", include("goals.urls")),
    path("api/recurrences/", include("recurrences.urls")),
    path("api/installments/", include("installments.urls")),
    path("api/imports/", include("statements.urls")),
    path("api/assistant/", include("assistant.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
]
