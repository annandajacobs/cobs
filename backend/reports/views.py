from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from . import selectors
from .serializers import (
    ByCategorySerializer,
    CategoryQuerySerializer,
    MonthlyQuerySerializer,
    MonthlySerializer,
    SummaryQuerySerializer,
    SummarySerializer,
)


def _query(serializer_class, request):
    serializer = serializer_class(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class SummaryView(APIView):
    @extend_schema(parameters=[SummaryQuerySerializer], responses=SummarySerializer)
    def get(self, request):
        params = _query(SummaryQuerySerializer, request)
        data = selectors.summary(request.user, params.get("month"))
        return Response(SummarySerializer(data).data)


class ByCategoryView(APIView):
    @extend_schema(parameters=[CategoryQuerySerializer], responses=ByCategorySerializer)
    def get(self, request):
        params = _query(CategoryQuerySerializer, request)
        data = selectors.by_category(request.user, params.get("month"), params["type"])
        return Response(ByCategorySerializer(data).data)


class MonthlyView(APIView):
    @extend_schema(
        parameters=[MonthlyQuerySerializer],
        responses=MonthlySerializer(many=True),
    )
    def get(self, request):
        params = _query(MonthlyQuerySerializer, request)
        data = selectors.monthly_evolution(
            request.user, params["months"], params.get("until")
        )
        return Response(MonthlySerializer(data, many=True).data)
