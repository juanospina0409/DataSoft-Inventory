"""Control de acceso: Django valida la sesión y lleva la cuenta de los usos diarios."""

import os
from http.cookiejar import DefaultCookiePolicy
from typing import Annotated

import requests
from clients.http_errors import json_object, rejected, unreachable
from fastapi import Depends, Header, Request
from request_logging import HEADER, request_id
from schemas import ProductoDTO
from service_errors import ServiceError

LARGO_MAXIMO_EQUIPO = 64

# Reuses the connection: opening one for each call to Django means a TLS handshake every time
django_http = requests.Session()
# It is shared by all users, so it must not keep cookies from one request to the next
django_http.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))


def _consultar_django(metodo: str, ruta: str, token: str, **opciones) -> requests.Response:
    # Se lee en cada llamada porque main.py carga el .env después de importar este módulo
    backend = os.environ['BACKEND_URL'].rstrip('/')
    headers = {'Authorization': token, HEADER: request_id.get(), **opciones.pop('headers', {})}
    try:
        # Margen amplio: Render puede tardar en despertar al backend
        respuesta = django_http.request(metodo, f'{backend}{ruta}', headers=headers, timeout=60, **opciones)
    except requests.exceptions.RequestException as error:
        raise unreachable('Django', error) from error
    if respuesta.status_code >= 400:
        raise _django_error(respuesta)
    return respuesta


def _django_error(response: requests.Response) -> ServiceError:
    """Django already explains its errors, and only sends the cause to whoever can see it."""
    body = json_object(response)
    # The browser must act on these two. Any other one is a failure between the servers
    status_code = response.status_code if response.status_code in (401, 429) else 503
    if not body.get('detail'):
        error = rejected('Django', response)
        error.status_code = status_code
        return error
    return ServiceError(body['detail'], body.get('code', 'django_error'), status_code, body.get('cause', ''))


def require_token(authorization: Annotated[str, Header()] = '') -> str:
    """Only checks that there is a token, not that it is valid."""
    if not authorization:
        raise ServiceError('Debes iniciar sesión para usar esta función.', 'not_authenticated', 401)
    return authorization


# Only for routes whose first call to Django already requires a session: asking twice doubles the wait
UncheckedSession = Annotated[str, Depends(require_token)]


def exigir_sesion(request: Request, authorization: UncheckedSession) -> str:
    """Devuelve el encabezado de autorización después de comprobarlo con Django."""
    profile = _consultar_django('GET', '/api/auth/me/', authorization).json()
    request.state.is_main_account = profile.get('es_principal', False)
    return authorization


Sesion = Annotated[str, Depends(exigir_sesion)]


def _ip_del_visitante(request: Request) -> str:
    # Render recibe el tráfico a través de Cloudflare, que escribe este encabezado.
    # X-Forwarded-For no sirve: Render conserva el valor que envíe el visitante.
    return request.headers.get('cf-connecting-ip') or (request.client.host if request.client else 'desconocida')


def consumir_uso(servicio: str, request: Request, sesion: str) -> int:
    """Descuenta un uso diario de 'ia' o 'correo' y devuelve los que le quedan al equipo."""
    respuesta = _consultar_django(
        'POST',
        f'/api/uso/{servicio}/',
        sesion,
        headers={'X-Clave-Interna': os.getenv('INTERNAL_API_KEY', '')},
        json={
            'equipo': request.headers.get('x-equipo', '')[:LARGO_MAXIMO_EQUIPO],
            'ip': _ip_del_visitante(request),
        },
    )
    return respuesta.json()['restantes']


def fetch_products(sesion: str) -> list[ProductoDTO]:
    response = _consultar_django('GET', '/api/productos/', sesion)
    return [ProductoDTO(**product, empresa_nombre=product['empresa_detalle']['nombre']) for product in response.json()]


def fetch_audit_chain(sesion: str) -> tuple[list[dict], bool]:
    """Returns the chain and whether it matches the seal that only Django can check."""
    response = _consultar_django('GET', '/api/auditoria/', sesion)
    seal = response.headers.get('X-Audit-Seal')
    # Without the seal there is no way to know, so it is not reported as valid nor as altered
    if seal is None:
        raise ServiceError('Django no informó si la cadena conserva su sello.', 'missing_seal', 503)
    return response.json(), seal == 'valid'
