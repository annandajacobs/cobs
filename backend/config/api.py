"""Peças compartilhadas da camada HTTP."""

from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import authentication, exceptions, pagination, views
from rest_framework.settings import api_settings


class SessionAuthentication(authentication.SessionAuthentication):
    """Sessão do Django, respondendo 401 (e não 403) a requisições anônimas."""

    def authenticate_header(self, request):
        return "Session"


class DefaultPagination(pagination.PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def exception_handler(exc, context):
    """Converte erros de validação da camada de domínio em respostas 400."""
    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "error_dict"):
            detail = exc.message_dict
            if NON_FIELD_ERRORS in detail:
                key = api_settings.NON_FIELD_ERRORS_KEY
                detail[key] = detail.pop(NON_FIELD_ERRORS)
        else:
            detail = {api_settings.NON_FIELD_ERRORS_KEY: exc.messages}
        exc = exceptions.ValidationError(detail)
    return views.exception_handler(exc, context)
