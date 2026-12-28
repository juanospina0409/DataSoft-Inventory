"""Control de acceso: Django valida la sesión y lleva la cuenta de los usos diarios."""

import os
from http.cookiejar import DefaultCookiePolicy
from typing import Annotated

import requests
from fastapi import Depends, Header, HTTPException, Request
from request_logging import HEADER, logger, request_id
from schemas import ProductoDTO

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
    except requests.exceptions.RequestException:
        logger.exception('Could not reach Django')
        raise HTTPException(status_code=503, detail='No se pudo verificar la sesión. Intenta de nuevo en un momento.')
    if respuesta.status_code == 401:
        raise HTTPException(status_code=401, detail='Tu sesión no es válida. Vuelve a iniciar sesión.')
    return respuesta


def require_token(authorization: Annotated[str, Header()] = '') -> str:
    """Only checks that there is a token, not that it is valid."""
    if not authorization:
        raise HTTPException(status_code=401, detail='Debes iniciar sesión para usar esta función.')
    return authorization


# Only for routes whose first call to Django already requires a session: asking twice doubles the wait
UncheckedSession = Annotated[str, Depends(require_token)]


def exigir_sesion(authorization: UncheckedSession) -> str:
    """Devuelve el encabezado de autorización después de comprobarlo con Django."""
    if _consultar_django('GET', '/api/auth/me/', authorization).status_code != 200:
        raise HTTPException(status_code=503, detail='No se pudo verificar la sesión. Intenta de nuevo en un momento.')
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
    if respuesta.status_code == 429:
        raise HTTPException(
            status_code=429, detail='Se alcanzó el límite de usos de hoy para esta función. Vuelve a intentarlo mañana.'
        )
    if respuesta.status_code != 200:
        logger.error('Django rejected the use of %s: %s. Check INTERNAL_API_KEY.', servicio, respuesta.status_code)
        raise HTTPException(status_code=503, detail='Esta función no está disponible en este momento.')
    return respuesta.json()['restantes']


def fetch_products(sesion: str) -> list[ProductoDTO]:
    response = _consultar_django('GET', '/api/productos/', sesion)
    if response.status_code != 200:
        logger.error('Django responded %s when listing the products', response.status_code)
        raise HTTPException(status_code=503, detail='No se pudo leer el inventario. Intenta de nuevo en un momento.')
    return [ProductoDTO(**product, empresa_nombre=product['empresa_detalle']['nombre']) for product in response.json()]


def fetch_audit_chain(sesion: str) -> tuple[list[dict], bool]:
    """Returns the chain and whether it matches the seal that only Django can check."""
    response = _consultar_django('GET', '/api/auditoria/', sesion)
    seal = response.headers.get('X-Audit-Seal')
    # Without the seal there is no way to know, so it is not reported as valid nor as altered
    if response.status_code != 200 or seal is None:
        raise HTTPException(status_code=503, detail='No se pudo leer el libro de auditoría.')
    return response.json(), seal == 'valid'
