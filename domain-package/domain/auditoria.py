"""Reglas de la cadena de auditoría. Django escribe los bloques y FastAPI los verifica."""

import hashlib

from pydantic import BaseModel

HASH_INICIAL = '0'

# Action that Django records when the chain does not match its seal
SEAL_ALERT = 'ALERTA_SELLO'


class Bloque(BaseModel):
    index: int
    timestamp: float
    action: str
    details: str
    previous_hash: str
    hash: str


def calcular_hash(index: int, timestamp: float, action: str, details: str, previous_hash: str) -> str:
    value = f'{index}{timestamp}{action}{details}{previous_hash}'
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def cadena_es_valida(bloques: list[Bloque]) -> bool:
    """Comprueba que ningún bloque se haya alterado, quitado o cambiado de lugar."""
    hash_anterior = HASH_INICIAL
    for posicion, bloque in enumerate(bloques):
        esperado = calcular_hash(bloque.index, bloque.timestamp, bloque.action, bloque.details, bloque.previous_hash)
        if (bloque.index, bloque.previous_hash, bloque.hash) != (posicion, hash_anterior, esperado):
            return False
        hash_anterior = bloque.hash
    return True
