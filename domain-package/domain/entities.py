from typing import Dict

from pydantic import BaseModel, EmailStr, Field, field_validator
from pydantic_core import PydanticCustomError


class Empresa(BaseModel):
    nit: str = Field(..., description='Llave primaria única de la empresa')
    nombre: str = Field(..., min_length=2)
    direccion: str
    telefono: str

    @field_validator('nit')
    @classmethod
    def validate_nit(cls, nit: str) -> str:
        # The NIT identifies the company in the URL: with '/' or only dots it could not be edited or deleted
        if '/' in nit or not any(char.isalnum() for char in nit):
            raise PydanticCustomError('invalid_nit', "El NIT debe tener letras o números y no puede incluir '/'")
        return nit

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

    class Config:
        from_attributes = True


class Usuario(BaseModel):
    correo: EmailStr  # Valida automáticamente que sea un correo real
    contrasena_encriptada: str
    rol: str = Field(..., description="Debe ser 'Administrador' o 'Externo'")

    class Config:
        from_attributes = True
