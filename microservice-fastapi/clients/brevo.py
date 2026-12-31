"""Sends emails through the Brevo REST API."""

import base64
import os

from .http_errors import post

URL = 'https://api.brevo.com/v3/smtp/email'
TIMEOUT_SECONDS = 15
DEFAULT_SENDER = 'ohdude040904@gmail.com'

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
    headers = {'api-key': api_key, 'Accept': 'application/json'}
    post('Brevo', URL, headers, payload, TIMEOUT_SECONDS)
