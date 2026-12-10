from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import selectors, services
from .models import Budget
from .serializers import (
    BudgetSerializer,
    CopyResultSerializer,
    CopySerializer,
    MonthQuerySerializer,
)


class BudgetListCreateView(generics.ListCreateAPIView):
    """Orçamentos de um mês (`?month=AAAA-MM`, padrão: mês atual)."""

    serializer_class = BudgetSerializer
    pagination_class = None

    @extend_schema(parameters=[MonthQuerySerializer])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return Budget.objects.none()
        query = MonthQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return selectors.budgets_for(
            self.request.user, query.validated_data.get("month")
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class BudgetDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = BudgetSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Budget.objects.none()
        return Budget.objects.filter(user=self.request.user).select_related(
            "category", "user"
        )

    def get_object(self):
        return selectors.attach_consumption([super().get_object()])[0]

    def perform_destroy(self, instance):
        services.delete_budget(budget=instance)


class BudgetCopyView(APIView):
    """Copia para o mês informado os orçamentos do mês anterior."""

    @extend_schema(request=CopySerializer, responses=CopyResultSerializer)
    def post(self, request):
        serializer = CopySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = services.copy_budgets(
            user=request.user, month=serializer.validated_data["month"]
        )
        return Response({"created": created}, status=status.HTTP_201_CREATED)
