"""Every error of this service is a ServiceError, and becomes a response only here.

`message` says what failed and anyone can see it. `cause` is what the failing service or library
answered: it can include addresses or account data, so only the main account sees it.
"""

import os

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from request_logging import logger, request_id

SECRETS = ('GEMINI_API_KEY', 'BREVO_API_KEY', 'INTERNAL_API_KEY')
MIN_SECRET_LENGTH = 8  # Anything shorter could be part of a normal word
MAX_CAUSE_LENGTH = 1000


def _hide_secrets(text: str) -> str:
    for name in SECRETS:
        value = os.getenv(name, '')
        if len(value) >= MIN_SECRET_LENGTH:
            text = text.replace(value, '***')
    return text


class ServiceError(Exception):
    def __init__(self, message: str, code: str, status_code: int = 502, cause: str = ''):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.cause = _hide_secrets(cause)[:MAX_CAUSE_LENGTH]
        # The whole text, for the console: it is all there is if the service cannot even start
        super().__init__(f'{message} {self.cause}'.strip())


def require_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ServiceError(
            'Esta función no está configurada en el servidor.', 'missing_setting', 503, cause=f'{name} is not set'
        )
    return value


def report_service_error(request: Request, error: ServiceError) -> JSONResponse:
    if error.status_code >= 500:
        place = f'{request.method} {request.url.path}'
        logger.error('%s: %s: %s %s', place, error.code, error.message, error.cause, exc_info=error.__cause__)
    body = {'detail': error.message, 'code': error.code, 'request_id': request_id.get()}
    if error.cause and request.state.is_main_account:
        body['cause'] = error.cause
    return JSONResponse(body, status_code=error.status_code)


def report_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    problems = {str(problem['loc'][-1]): problem['msg'] for problem in error.errors()}
    cause = '; '.join(f'{field}: {reason}' for field, reason in problems.items())
    return report_service_error(
        request, ServiceError(f'Datos no válidos: {", ".join(problems)}.', 'invalid_request', 422, cause)
    )


async def report_unexpected_errors(request: Request, call_next):
    """Middleware: an error that nobody foresaw has the same shape as the others."""
    request.state.is_main_account = False  # Until Django says otherwise
    try:
        return await call_next(request)
    except Exception as exc:
        name = type(exc).__name__
        error = ServiceError(f'Error inesperado en FastAPI ({name}).', 'unexpected_error', 500, f'{name}: {exc}')
        error.__cause__ = exc
        return report_service_error(request, error)
