"""Failures of the external services, with a message that is safe to show to the user."""

import os

from request_logging import logger


class ServiceError(Exception):
    """The details go to the logs: the user only sees `message`."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def require_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        logger.error('%s is not set', name)
        raise ServiceError('Esta función no está disponible en este momento.', status_code=503)
    return value
