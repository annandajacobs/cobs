from django.urls import path

from . import views

urlpatterns = [
    path("", views.AccountListCreateView.as_view(), name="account-list-create"),
    path("<int:pk>/", views.AccountDetailView.as_view(), name="account-detail"),
    path(
        "<int:pk>/invoices/",
        views.InvoiceListView.as_view(),
        name="account-invoices",
    ),
    path(
        "<int:pk>/invoices/<str:month>/",
        views.InvoiceDetailView.as_view(),
        name="account-invoice",
    ),
    path(
        "<int:pk>/invoices/<str:month>/pay/",
        views.InvoicePayView.as_view(),
        name="account-invoice-pay",
    ),
]
