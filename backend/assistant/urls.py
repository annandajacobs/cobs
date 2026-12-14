from django.urls import path

from .views import ChatView, StatusView

urlpatterns = [
    path("", StatusView.as_view(), name="assistant-status"),
    path("chat/", ChatView.as_view(), name="assistant-chat"),
]
