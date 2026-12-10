from django.urls import path

from . import views

urlpatterns = [
    path("", views.GoalListCreateView.as_view(), name="goal-list-create"),
    path("<int:pk>/", views.GoalDetailView.as_view(), name="goal-detail"),
    path(
        "<int:goal_pk>/contributions/",
        views.ContributionListCreateView.as_view(),
        name="goal-contributions",
    ),
    path(
        "<int:goal_pk>/contributions/<int:pk>/",
        views.ContributionDetailView.as_view(),
        name="goal-contribution-detail",
    ),
]
