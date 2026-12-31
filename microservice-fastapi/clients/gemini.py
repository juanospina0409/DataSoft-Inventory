"""Suggests product descriptions with the Gemini API."""

import os

from service_errors import ServiceError

from .http_errors import json_object, post

URL = 'https://generativelanguage.googleapis.com/v1/models/{model}:generateContent'
DEFAULT_MODEL = 'gemini-3.5-flash-lite'
TIMEOUT_SECONDS = 12


def suggest_description(api_key: str, nombre: str, caracteristicas: str) -> str:
    prompt = (
        f'Actúa como un experto en redacción de catálogos y marketing. '
        f'Optimiza la descripción del siguiente producto para el inventario de la empresa, '
        f'haciéndola más atractiva, descriptiva y profesional. '
        f"Nombre del Producto: '{nombre}'. Características actuales: '{caracteristicas}'. "
        f'Devuelve únicamente la descripción optimizada resultante, sin notas, saludos ni comentarios. '
        # The pages show the text as it comes: Markdown marks would be visible
        f'Escríbela en texto plano, sin formato Markdown: nada de asteriscos, títulos ni listas.'
    )
    response = post(
        'Google Gemini',
        # Google retires its models from time to time: this allows changing it without a new version
        URL.format(model=os.getenv('GEMINI_MODEL') or DEFAULT_MODEL),
        # The key goes in a header: in the URL it would show up in error messages and logs
        headers={'x-goog-api-key': api_key},
        payload={'contents': [{'parts': [{'text': prompt}]}]},
        timeout=TIMEOUT_SECONDS,
    )
    body = json_object(response)
    try:
        return body['candidates'][0]['content']['parts'][0]['text'].strip()
    except (KeyError, IndexError, TypeError) as error:
        raise ServiceError(
            f'Google Gemini no devolvió texto (motivo: {_reason_without_text(body)}).',
            'empty_answer',
            cause=response.text,
        ) from error


def _reason_without_text(body: dict) -> str:
    """The one that Gemini gives, for example when its safety filters block the answer."""
    blocked = (body.get('promptFeedback') or {}).get('blockReason')
    finished = [candidate.get('finishReason') for candidate in body.get('candidates') or []]
    return blocked or next(filter(None, finished), 'respuesta vacía')
