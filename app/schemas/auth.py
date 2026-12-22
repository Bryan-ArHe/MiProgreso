import re
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator


def _normalizar_telefono_bolivia(valor: str) -> str:
    digitos = re.sub(r"\D", "", valor)
    # Celular boliviano de 8 dígitos (empieza con 6 o 7)
    if len(digitos) == 8 and digitos[0] in {"6", "7"}:
        return f"591{digitos}"
    # Ya viene con código de país 591 + 8 dígitos
    if len(digitos) == 11 and digitos.startswith("591") and digitos[3] in {"6", "7"}:
        return digitos
    raise ValueError(
        "Ingresa un número de celular válido de Bolivia (8 dígitos, ej. 71234567)"
    )


class UsuarioCreate(BaseModel):
    nombres: str = Field(..., min_length=2, max_length=100)
    apellidos: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    telefono: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=6)

    @field_validator("nombres", "apellidos")
    @classmethod
    def limpiar_texto(cls, v: str) -> str:
        limpio = v.strip()
        if len(limpio) < 2:
            raise ValueError("Debe tener al menos 2 caracteres válidos")
        return limpio

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, v: str) -> str:
        return _normalizar_telefono_bolivia(v)


class TelefonoUpdate(BaseModel):
    telefono: str = Field(..., min_length=8, max_length=20)

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, v: str) -> str:
        return _normalizar_telefono_bolivia(v)


class UsuarioOut(BaseModel):
    id: UUID
    nombres: str
    apellidos: str
    email: EmailStr
    telefono: str | None = None
    activo: bool
    rol_nombre: str

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"