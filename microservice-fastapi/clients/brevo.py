"""Sends emails through the Brevo REST API."""

import base64
import os

import requests
from request_logging import logger
from service_errors import ServiceError

URL = 'https://api.brevo.com/v3/smtp/email'
TIMEOUT_SECONDS = 15
DEFAULT_SENDER = 'ohdude040904@gmail.com'
FAILURE_MESSAGE = 'No se pudo enviar el correo. Intenta de nuevo en un momento.'

EMAIL_BODY = """
    <h3>Hola,</h3>
    <p>Adjunto encontrarás el reporte en formato PDF con la información consolidada de los productos por empresa.</p>
    <br>
    <p>Atentamente,<br><strong>DataSoft Inventory</strong></p>
"""


def send_report(api_key: str, recipient: str, pdf: bytes) -> None:
    payload = {
        # The sender must be verified in Brevo
        'sender': {'name': 'DataSoft Inventory', 'email': os.getenv('BREVO_SENDER_EMAIL') or DEFAULT_SENDER},
        'to': [{'email': recipient}],
        'subject': 'Reporte de Inventario - DataSoft Inventory',
        'htmlContent': EMAIL_BODY,
        'attachment': [{'name': 'reporte_inventario.pdf', 'content': base64.b64encode(pdf).decode('ascii')}],
    }
    try:
        response = requests.post(
            URL, headers={'api-key': api_key, 'Accept': 'application/json'}, json=payload, timeout=TIMEOUT_SECONDS
        )
    except requests.exceptions.RequestException:
        logger.exception('Could not connect to Brevo')
        raise ServiceError(FAILURE_MESSAGE)

    if response.status_code not in (200, 201):
        logger.error('Brevo responded %s: %s', response.status_code, response.text)
        raise ServiceError(FAILURE_MESSAGE)
