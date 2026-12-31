"""Every error of the API becomes a response here, with the same shape as in FastAPI.

`detail` says what failed and anyone can see it. `cause` can include internal data, so only the main
account receives it. Errors of a form keep their own shape: a list per field.
"""

import math

from django.http import Http404
from django.utils.log import log_response
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, NotFound, Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .request_logging import request_id


class RequestError(APIException):
    """The request cannot be completed, for a reason that the user must know."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message, code, status_code=None):
        super().__init__(message, code)
        self.status_code = status_code or self.status_code


def _with_own_message(exc):
    # The messages of the libraries are in English or name internal classes
    if isinstance(exc, Http404):
        return NotFound('Ese registro no existe o ya se eliminó.')
    if isinstance(exc, Throttled) and exc.wait is not None:
        exc.detail = ErrorDetail(f'Demasiados intentos. Espera {math.ceil(exc.wait / 60)} min.', exc.default_code)
    return exc


def _is_main_account(request):
    # Not `request.user`: if reading the session is what failed, it would try again
    return getattr(getattr(request, '_user', None), 'is_admin', False)


def handle_exception(exc, context):
    request = context['request']
    exc = _with_own_message(exc)
    response = exception_handler(exc, context)
    if response is not None:
        if isinstance(response.data, dict) and 'detail' in response.data:
            response.data.update(code=exc.get_codes(), request_id=request_id.get())
        return response

    name = type(exc).__name__
    data = {
        'detail': f'Error inesperado en Django ({name}).',
        'code': 'unexpected_error',
        'request_id': request_id.get(),
    }
    if _is_main_account(request):
        data['cause'] = f'{name}: {exc}'
    response = Response(data, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    log_response('%s: %s', name, request.path, response=response, request=request, exception=exc)
    return response
