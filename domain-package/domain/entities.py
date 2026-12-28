from typing import Any, Dict

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

CURRENCIES = ('USD', 'COP', 'EUR')
MAX_PRICE = 999_999_999_999
MAX_DESCRIPTION_LENGTH = 5000


class Empresa(BaseModel):
    nit: str = Field(..., description='Llave primaria única de la empresa')
    nombre: str
    direccion: str
    telefono: str

    @field_validator('nit')
    @classmethod
    def validate_nit(cls, nit: str) -> str:
        # The NIT identifies the company in the URL: with '/' or only dots it could not be edited or deleted
        if '/' in nit or not any(char.isalnum() for char in nit):
            raise PydanticCustomError('invalid_nit', "El NIT debe tener letras o números y no puede incluir '/'")
        return nit

    @field_validator('nombre')
    @classmethod
    def validate_nombre(cls, nombre: str) -> str:
        if len(nombre) < 2:
            raise PydanticCustomError('name_too_short', 'El nombre debe tener al menos 2 caracteres')
        return nombre

    class Config:
        # Esto permite que Pydantic interactúe fácilmente con objetos ORM
        from_attributes = True


class Producto(BaseModel):
    codigo: str = Field(..., description='Código único del producto')
    nombre: str
    caracteristicas: str
    # Precio en varias monedas
    # Un diccionario ej: {"USD": 100.0, "COP": 390000.0}
    precios: Dict[str, float] = Field(..., description='Diccionario de precios por moneda')
    cantidad: int = Field(..., ge=0, description='Cantidad disponible en inventario')
    empresa_nit: str

    @field_validator('caracteristicas')
    @classmethod
    def validate_caracteristicas(cls, caracteristicas: str) -> str:
        if len(caracteristicas) > MAX_DESCRIPTION_LENGTH:
            raise PydanticCustomError(
                'description_too_long', f'Las características no pueden superar {MAX_DESCRIPTION_LENGTH} caracteres'
            )
        return caracteristicas

    @field_validator('precios', mode='before')
    @classmethod
    def validate_precios(cls, precios: Any) -> Any:
        if not isinstance(precios, dict) or not precios:
            raise PydanticCustomError('missing_price', 'Ingresa al menos un precio en alguna moneda')
        for currency, price in precios.items():
            if currency not in CURRENCIES:
                raise PydanticCustomError('invalid_currency', f'Las monedas permitidas son {", ".join(CURRENCIES)}')
            # bool is a subclass of int. NaN and Infinity fail the range check
            is_number = isinstance(price, (int, float)) and not isinstance(price, bool)
            if not is_number or not 0 <= price <= MAX_PRICE:
                raise PydanticCustomError(
                    'invalid_price', f'El precio en {currency} debe ser un número entre 0 y {MAX_PRICE}'
                )
        return precios

    class Config:
        from_attributes = True
