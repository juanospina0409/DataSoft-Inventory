"""Stock rules: every change is an entry, an exit or an adjustment."""

from pydantic import BaseModel, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

ENTRADA, SALIDA, AJUSTE = 'entrada', 'salida', 'ajuste'
# The most that the database can store
MAX_STOCK = 2_147_483_647
MAX_REASON_LENGTH = 200


class Movimiento(BaseModel):
    # They go first because the rules of the other fields depend on them
    tipo: str
    stock: int = Field(..., ge=0, description='Stock antes del movimiento')
    # Units that come in or go out. In an adjustment, the units actually counted
    cantidad: int
    motivo: str = ''

    @field_validator('tipo')
    @classmethod
    def validate_tipo(cls, tipo: str) -> str:
        if tipo not in (ENTRADA, SALIDA, AJUSTE):
            raise PydanticCustomError('invalid_type', 'El tipo debe ser entrada, salida o ajuste')
        return tipo

    @field_validator('cantidad')
    @classmethod
    def validate_cantidad(cls, cantidad: int, info: ValidationInfo) -> int:
        kind, stock = info.data.get('tipo'), info.data.get('stock')
        if kind is None or stock is None:
            return cantidad  # Already rejected because of those fields
        if kind == AJUSTE:
            if cantidad < 0:
                raise PydanticCustomError('negative_count', 'La cantidad contada no puede ser negativa')
            if cantidad == stock:
                raise PydanticCustomError('no_change', f'El stock ya es {stock}: no hay nada que ajustar')
        elif cantidad < 1:
            raise PydanticCustomError('no_units', 'La cantidad debe ser mayor que cero')
        if kind == SALIDA and cantidad > stock:
            raise PydanticCustomError('not_enough_stock', f'No hay stock suficiente: quedan {stock}')
        if (stock + cantidad if kind == ENTRADA else cantidad) > MAX_STOCK:
            raise PydanticCustomError('too_much_stock', f'El stock no puede superar {MAX_STOCK}')
        return cantidad

    @field_validator('motivo')
    @classmethod
    def validate_motivo(cls, motivo: str, info: ValidationInfo) -> str:
        if len(motivo) > MAX_REASON_LENGTH:
            raise PydanticCustomError('reason_too_long', f'El motivo no puede superar {MAX_REASON_LENGTH} caracteres')
        # An entry or an exit explains itself; an adjustment does not
        if info.data.get('tipo') == AJUSTE and not motivo.strip():
            raise PydanticCustomError('missing_reason', 'Explica el motivo del ajuste')
        return motivo.strip()

    @property
    def cambio(self) -> int:
        """Units added to the stock, or removed from it if negative."""
        return {ENTRADA: self.cantidad, SALIDA: -self.cantidad, AJUSTE: self.cantidad - self.stock}[self.tipo]
