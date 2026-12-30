"""Registro de auditoría: lo escribe el servidor, en la misma transacción que cada cambio."""

import time

from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac
from domain.auditoria import HASH_INICIAL, SEAL_ALERT, calcular_hash
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import AuditSealModel, BloqueAuditoriaModel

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


def sign_seal(index, block_hash):
    return salted_hmac('audit-seal', f'{index}:{block_hash}', algorithm='sha256').hexdigest()


def seal_matches(last_block):
    seal = AuditSealModel.objects.first()
    if seal is None or last_block is None:
        return seal is None and last_block is None
    return (seal.index, seal.hash) == (last_block.index, last_block.hash) and constant_time_compare(
        seal.signature, sign_seal(seal.index, seal.hash)
    )


def _append(previous, action, details):
    index = previous.index + 1
    return BloqueAuditoriaModel.objects.create(index=index, **_datos_del_bloque(index, action, details, previous.hash))


def registrar(action, details, actor=None):
    """Without an actor, the change is recorded as made by the application itself."""
    with transaction.atomic():
        _, chain_created = BloqueAuditoriaModel.objects.get_or_create(
            index=0,
            defaults=_datos_del_bloque(0, 'GENESIS', 'Creación de la cadena de auditoría criptográfica', HASH_INICIAL),
        )
        # Bloquear el primer bloque pone en fila los registros simultáneos
        BloqueAuditoriaModel.objects.select_for_update().get(index=0)
        last = BloqueAuditoriaModel.objects.latest('index')

        is_first_use = chain_created and not AuditSealModel.objects.exists()
        if not is_first_use and not seal_matches(last):
            # The app keeps working, but the mismatch stays on record before sealing again
            last = _append(
                last, SEAL_ALERT, 'La cadena no coincidía con su sello: pudo modificarse fuera de la aplicación'
            )

        # The ID and not the email: any logged-in user can read the chain
        author = f'usuario #{actor.pk}' if actor else 'sistema'
        last = _append(last, action, f'{details} ({author})')
        AuditSealModel.objects.update_or_create(
            pk=1, defaults={'index': last.index, 'hash': last.hash, 'signature': sign_seal(last.index, last.hash)}
        )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def listar_bloques(request):
    """Cadena completa, para que FastAPI la verifique."""
    with transaction.atomic():
        # Same lock as when writing: otherwise a new block could slip in between the chain and its seal
        BloqueAuditoriaModel.objects.select_for_update().filter(index=0).first()
        bloques = list(BloqueAuditoriaModel.objects.values(*CAMPOS))
        sealed = seal_matches(BloqueAuditoriaModel.objects.order_by('-index').first())
    # Django reports on the seal because only Django has the key that signs it
    return Response(bloques, headers={'X-Audit-Seal': 'valid' if sealed else 'invalid'})
