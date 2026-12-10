from django.urls import path

from .views import BudgetCopyView, BudgetDetailView, BudgetListCreateView

urlpatterns = [
    path("", BudgetListCreateView.as_view(), name="budget-list-create"),
    path("copy/", BudgetCopyView.as_view(), name="budget-copy"),
    path("<int:pk>/", BudgetDetailView.as_view(), name="budget-detail"),
]
