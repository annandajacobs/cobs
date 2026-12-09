from rest_framework import generics

from . import selectors, services
from .models import Category
from .serializers import CategorySerializer


class CategoryQuerysetMixin:
    serializer_class = CategorySerializer
    filterset_fields = ["is_active", "type"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return Category.objects.none()
        return selectors.categories_for(self.request.user)


class CategoryListCreateView(CategoryQuerysetMixin, generics.ListCreateAPIView):
    pagination_class = None

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CategoryDetailView(CategoryQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_destroy(self, instance):
        services.delete_category(category=instance)
