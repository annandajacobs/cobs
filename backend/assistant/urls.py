from django.urls import path

from .views import (
    CategorizeTransactionsView,
    CategorizeView,
    ChatView,
    StatusView,
)

urlpatterns = [
    path("", StatusView.as_view(), name="assistant-status"),
    path("chat/", ChatView.as_view(), name="assistant-chat"),
    path("categorize/", CategorizeView.as_view(), name="assistant-categorize"),
    path(
        "categorize-transactions/",
        CategorizeTransactionsView.as_view(),
        name="assistant-categorize-transactions",
    ),
]
