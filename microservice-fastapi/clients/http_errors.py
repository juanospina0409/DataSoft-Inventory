"""Turns the failures of another service into a ServiceError, without losing what it answered."""

import requests
from service_errors import ServiceError


def json_object(response: requests.Response) -> dict:
    try:
        body = response.json()
    except ValueError:  # For example, an HTML page from a proxy
        return {}
    return body if isinstance(body, dict) else {}


def unreachable(service: str, error: requests.exceptions.RequestException) -> ServiceError:
    name = type(error).__name__
    return ServiceError(f'{service} no respondió ({name}).', 'service_unreachable', 503, f'{name}: {error}')


def rejected(service: str, response: requests.Response) -> ServiceError:
    """Google sends {"error": {"status", "message"}}, and Brevo {"code", "message"}."""
    body = json_object(response)
    details = body.get('error') if isinstance(body.get('error'), dict) else body
    name = details.get('status') or details.get('code')
    label = f'{response.status_code} {name}' if name else response.status_code
    return ServiceError(
        f'{service} respondió con el error {label}.',
        'service_rejected',
        cause=str(details.get('message') or response.text),
    )


def post(service: str, url: str, headers: dict, payload: dict, timeout: int) -> requests.Response:
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.exceptions.RequestException as error:
        raise unreachable(service, error) from error
    if response.status_code >= 400:
        raise rejected(service, response)
    return response
