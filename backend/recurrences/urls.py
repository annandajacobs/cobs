from django.urls import path

from . import views

urlpatterns = [
    path("", views.RecurrenceListCreateView.as_view(), name="recurrence-list-create"),
    path(
        "generate/", views.RecurrenceGenerateView.as_view(), name="recurrence-generate"
    ),
    path("<int:pk>/", views.RecurrenceDetailView.as_view(), name="recurrence-detail"),
    path(
        "<int:pk>/pause/", views.RecurrencePauseView.as_view(), name="recurrence-pause"
    ),
    path(
        "<int:pk>/resume/",
        views.RecurrenceResumeView.as_view(),
        name="recurrence-resume",
    ),
]
