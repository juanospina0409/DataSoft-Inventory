"""Console logging, with the same format and request ID that Django uses."""

import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import JSONResponse

HEADER = 'X-Request-ID'
VALID_ID = re.compile(r'[A-Za-z0-9-]{1,64}')

request_id: ContextVar[str | None] = ContextVar('request_id', default=None)
logger = logging.getLogger('microservice')


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            'time': datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec='milliseconds'),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'request_id': request_id.get(),
        }
        if record.exc_info:
            event['exception'] = self.formatException(record.exc_info)
        return json.dumps(event, ensure_ascii=False)


def configure_logging() -> None:
    console = logging.StreamHandler()
    console.setFormatter(JSONFormatter())
    logger.handlers = [console]
    logger.setLevel(logging.INFO)


async def assign_request_id(request: Request, call_next):
    """Tags each request so it can also be traced in the Django logs."""
    received = request.headers.get(HEADER, '')
    current = received if VALID_ID.fullmatch(received) else uuid.uuid4().hex
    previous = request_id.set(current)
    try:
        response = await call_next(request)
    except Exception:
        logger.exception('Unexpected error: %s %s', request.method, request.url.path)
        response = JSONResponse({'detail': 'Ocurrió un error inesperado. Intenta de nuevo.'}, status_code=500)
    finally:
        request_id.reset(previous)
    response.headers[HEADER] = current
    return response
