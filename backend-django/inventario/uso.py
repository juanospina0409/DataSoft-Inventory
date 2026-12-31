"""Límites diarios de los servicios externos con cuota (Gemini y Brevo).

FastAPI consulta este endpoint antes de llamar a cada servicio. El conteo vive en la
base de datos porque la memoria de FastAPI se borra cada vez que Render lo suspende.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

from core.errors import RequestError
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from .models import UsoServicioModel

# Gemini renueva su cuota a medianoche del Pacífico (2 o 3 a. m. en Colombia)
ZONA_CUOTA = ZoneInfo('America/Los_Angeles')
DIAS_HISTORIAL = 30

LIMIT_MESSAGES = {
    'total': 'Entre todos los usuarios ya se hicieron los {} usos de hoy.',
    'ip': 'Desde tu red ya se hicieron los {} usos de hoy.',
    'equipo': 'Desde este equipo ya se hicieron los {} usos de hoy.',
}


class EsServicioInterno(BasePermission):
    """Solo FastAPI conoce la clave: así nadie puede falsificar su equipo o su IP."""

    message = 'Django no reconoció la clave interna de FastAPI.'

    def has_permission(self, request, view):
        clave = settings.INTERNAL_API_KEY
        return bool(clave) and constant_time_compare(request.headers.get('X-Clave-Interna', ''), clave)


def _anonimizar(valor):
    return salted_hmac('uso-servicios', valor, algorithm='sha256').hexdigest()


def consumir(servicio, equipo, ip):
    """Registra un uso y devuelve cuántos le quedan al equipo. Falla si se alcanzó algún límite."""
    limites = settings.LIMITES_USO[servicio]
    hoy = timezone.localdate(timezone=ZONA_CUOTA)
    # 'total' va primero: su bloqueo pone en fila los usos simultáneos
    claves = {
        'total': limites['total'],
        f'ip:{_anonimizar(ip)}': limites['ip'],
        # Sin identificador de equipo, la IP ocupa su lugar
        f'equipo:{_anonimizar(equipo or ip)}': limites['equipo'],
    }

    with transaction.atomic():
        contadores = []
        for clave, limite in claves.items():
            UsoServicioModel.objects.get_or_create(fecha=hoy, servicio=servicio, clave=clave)
            contador = UsoServicioModel.objects.select_for_update().get(fecha=hoy, servicio=servicio, clave=clave)
            if contador.cantidad >= limite:
                message = LIMIT_MESSAGES[clave.split(':')[0]].format(limite)
                raise RequestError(f'{message} Se renuevan en la madrugada.', 'daily_limit', 429)
            contadores.append(contador)

        for contador in contadores:
            contador.cantidad += 1
            contador.save(update_fields=['cantidad'])
        UsoServicioModel.objects.filter(fecha__lt=hoy - timedelta(days=DIAS_HISTORIAL)).delete()

    return min(limite - contador.cantidad for contador, limite in zip(contadores, claves.values()))


@api_view(['POST'])
@permission_classes([EsServicioInterno, IsAuthenticated])
def registrar_uso(request, servicio):
    if servicio not in settings.LIMITES_USO:
        raise RequestError('Servicio desconocido', 'unknown_service', 404)

    ip = str(request.data.get('ip') or '')
    if not ip:
        raise RequestError('Falta la IP', 'missing_ip')

    return Response({'restantes': consumir(servicio, str(request.data.get('equipo') or ''), ip)})
