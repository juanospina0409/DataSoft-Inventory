"""Suggests product descriptions with the Gemini API."""

import os

import requests
from request_logging import logger
from service_errors import ServiceError

URL = 'https://generativelanguage.googleapis.com/v1/models/{model}:generateContent'
DEFAULT_MODEL = 'gemini-3.5-flash-lite'
TIMEOUT_SECONDS = 12


def _failure_message(status_code: int) -> str:
    """Tells the user whether trying again makes sense. The response of Google only goes to the log."""
    if status_code == 429:
        return 'La IA alcanzó su límite de uso por ahora. Intenta de nuevo más tarde.'
    if status_code >= 500:
        return 'La IA está saturada en este momento. Intenta de nuevo en unos minutos.'
    # A retired model or a rejected key: it fails until someone fixes it
    return (
        'La IA no está disponible por un problema de configuración. Avisa al administrador: reintentar no lo soluciona.'
    )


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
    try:
        # The key goes in a header: in the URL it would show up in error messages and logs
        response = requests.post(
            # Google retires its models from time to time: this allows changing it without a new version
            URL.format(model=os.getenv('GEMINI_MODEL') or DEFAULT_MODEL),
            headers={'x-goog-api-key': api_key},
            json={'contents': [{'parts': [{'text': prompt}]}]},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.exceptions.RequestException:
        logger.exception('Could not connect to Gemini')
        raise ServiceError(
            'No se pudo conectar con el servicio de Inteligencia Artificial. Intenta de nuevo en un momento.',
            status_code=503,
        )

    if response.status_code != 200:
        logger.error('Gemini responded %s: %s', response.status_code, response.text)
        raise ServiceError(_failure_message(response.status_code))

    try:
        return response.json()['candidates'][0]['content']['parts'][0]['text'].strip()
    except (KeyError, IndexError, TypeError, ValueError):
        # For example, when Gemini blocks the answer with its safety filters
        logger.error('Gemini returned no text: %s', response.text)
        raise ServiceError('La IA no pudo generar una descripción. Prueba con otro texto.')
