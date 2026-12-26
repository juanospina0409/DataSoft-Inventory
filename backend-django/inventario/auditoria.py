"""Registro de auditoría: lo escribe el servidor, en la misma transacción que cada cambio."""

import time

from django.db import transaction
from domain.auditoria import HASH_INICIAL, calcular_hash
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import BloqueAuditoriaModel

CAMPOS = ['index', 'timestamp', 'action', 'details', 'previous_hash', 'hash']


def _datos_del_bloque(index, action, details, previous_hash):
    timestamp = time.time()
    return {
        'timestamp': timestamp,
        'action': action,
        'details': details,
        'previous_hash': previous_hash,
        'hash': calcular_hash(index, timestamp, action, details, previous_hash),
    }


def registrar(action, details):
    with transaction.atomic():
        BloqueAuditoriaModel.objects.get_or_create(
            index=0,
            defaults=_datos_del_bloque(0, 'GENESIS', 'Creación de la cadena de auditoría criptográfica', HASH_INICIAL),
        )
        # Bloquear el primer bloque pone en fila los registros simultáneos
        BloqueAuditoriaModel.objects.select_for_update().get(index=0)
        ultimo = BloqueAuditoriaModel.objects.latest('index')
        index = ultimo.index + 1
        BloqueAuditoriaModel.objects.create(index=index, **_datos_del_bloque(index, action, details, ultimo.hash))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def listar_bloques(request):
    """Cadena completa, para que FastAPI la verifique."""
    return Response(list(BloqueAuditoriaModel.objects.values(*CAMPOS)))
