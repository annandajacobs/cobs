"""Campos de serializer compartilhados entre os apps."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers


@extend_schema_field(OpenApiTypes.INT)
class OwnedRelatedField(serializers.PrimaryKeyRelatedField):
    """Só aceita registros do usuário autenticado.

    Ids de outros usuários são tratados como inexistentes, sem revelar nada.
    """

    def __init__(self, model, **kwargs):
        self.model = model
        super().__init__(**kwargs)

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return self.model.objects.none()
        return self.model.objects.filter(user=request.user)
