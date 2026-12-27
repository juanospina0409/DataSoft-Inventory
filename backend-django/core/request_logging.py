"""Console logging: one JSON line per event, tagged with the request ID."""

import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

HEADER = 'X-Request-ID'
VALID_ID = re.compile(r'[A-Za-z0-9-]{1,64}')

request_id = ContextVar('request_id', default=None)


class JSONFormatter(logging.Formatter):
    def format(self, record):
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


class RequestIDMiddleware:
    """Reuses the ID sent by FastAPI, or creates one, to trace a request across both services."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        received = request.headers.get(HEADER, '')
        current = received if VALID_ID.fullmatch(received) else uuid.uuid4().hex
        previous = request_id.set(current)
        try:
            response = self.get_response(request)
        finally:
            request_id.reset(previous)
        response[HEADER] = current
        return response
