from django.urls import path

from . import views

urlpatterns = [
    path("summary/", views.SummaryView.as_view(), name="dashboard-summary"),
    path("by-category/", views.ByCategoryView.as_view(), name="dashboard-by-category"),
    path("monthly/", views.MonthlyView.as_view(), name="dashboard-monthly"),
]
