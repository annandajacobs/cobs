from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .serializers import (
    ImportRequestSerializer,
    ImportResultSerializer,
    PreviewRequestSerializer,
    PreviewResponseSerializer,
)


def _validated(serializer_class, request):
    serializer = serializer_class(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class PreviewView(APIView):
    """Lê o arquivo e mostra o que seria importado, sem gravar."""

    # Única rota que aceita upload; o restante da API continua só com JSON.
    parser_classes = [MultiPartParser]

    @extend_schema(
        request={"multipart/form-data": PreviewRequestSerializer},
        responses=PreviewResponseSerializer,
    )
    def post(self, request):
        data = _validated(PreviewRequestSerializer, request)
        columns = {
            field: data[f"{field}_column"]
            for field in ("date", "amount", "description")
            if f"{field}_column" in data
        }
        lines = services.preview(
            account=data["account"],
            content=data["file"].read(),
            invert=data["invert"],
            invoice_month=data.get("invoice_month"),
            columns=columns if len(columns) == 3 else None,
        )
        return Response(PreviewResponseSerializer({"lines": lines}).data)


class ImportView(APIView):
    @extend_schema(
        request=ImportRequestSerializer, responses={201: ImportResultSerializer}
    )
    def post(self, request):
        data = _validated(ImportRequestSerializer, request)
        result = services.import_lines(user=request.user, **data)
        return Response(result, status=status.HTTP_201_CREATED)
