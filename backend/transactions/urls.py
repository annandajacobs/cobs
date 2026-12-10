from django.urls import path

from .views import (
    TransactionDetailView,
    TransactionListCreateView,
    TransactionRefundView,
)

urlpatterns = [
    path("", TransactionListCreateView.as_view(), name="transaction-list-create"),
    path("<int:pk>/", TransactionDetailView.as_view(), name="transaction-detail"),
    path(
        "<int:pk>/refund/", TransactionRefundView.as_view(), name="transaction-refund"
    ),
]
