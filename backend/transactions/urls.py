from django.urls import path

from .views import (
    TransactionBulkCategorizeView,
    TransactionBulkDeleteView,
    TransactionDetailView,
    TransactionListCreateView,
    TransactionRefundView,
)

urlpatterns = [
    path("", TransactionListCreateView.as_view(), name="transaction-list-create"),
    path(
        "bulk-delete/",
        TransactionBulkDeleteView.as_view(),
        name="transaction-bulk-delete",
    ),
    path(
        "bulk-categorize/",
        TransactionBulkCategorizeView.as_view(),
        name="transaction-bulk-categorize",
    ),
    path("<int:pk>/", TransactionDetailView.as_view(), name="transaction-detail"),
    path(
        "<int:pk>/refund/", TransactionRefundView.as_view(), name="transaction-refund"
    ),
]
