from django.urls import path

from . import views

urlpatterns = [
    path("ofx/preview/", views.OFXPreviewView.as_view(), name="ofx-preview"),
    path("ofx/", views.OFXImportView.as_view(), name="ofx-import"),
]
