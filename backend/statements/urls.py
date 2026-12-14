from django.urls import path

from . import views

urlpatterns = [
    path("preview/", views.PreviewView.as_view(), name="statement-preview"),
    path("", views.ImportView.as_view(), name="statement-import"),
]
