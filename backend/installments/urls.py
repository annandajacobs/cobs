from django.urls import path

from . import views

urlpatterns = [
    path("", views.PurchaseListCreateView.as_view(), name="installment-list-create"),
    path("<int:pk>/", views.PurchaseDetailView.as_view(), name="installment-detail"),
    path(
        "<int:pk>/cancel/",
        views.PurchaseCancelView.as_view(),
        name="installment-cancel",
    ),
]
