"""Data that the microservice receives from the browser and from Django."""

from typing import Any, Dict

from pydantic import BaseModel, EmailStr, Field, field_validator


class ProductoDTO(BaseModel):
    codigo: str
    nombre: str
    caracteristicas: str
    precios: Dict[str, float]
    cantidad: int
    empresa_nombre: str

    @field_validator('precios', mode='before')
    @classmethod
    def keep_valid_prices(cls, precios: Any) -> Any:
        # One invalid record saved before Django validated prices must not break the whole report
        if not isinstance(precios, dict):
            return {}
        return {currency: price for currency, price in precios.items() if isinstance(price, (int, float))}


class EmailSendDTO(BaseModel):
    email: EmailStr


class AISuggestDTO(BaseModel):
    # El tope evita que una sola petición gaste miles de tokens
    nombre: str = Field(max_length=255)
    caracteristicas: str = Field(max_length=5000)
