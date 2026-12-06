from uuid import UUID
from pydantic import BaseModel, EmailStr, Field


class UsuarioCreate(BaseModel):
    nombres: str = Field(..., min_length=2, max_length=100)
    apellidos: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)


class UsuarioOut(BaseModel):
    id: UUID
    nombres: str
    apellidos: str
    email: EmailStr
    activo: bool
    rol_nombre: str

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"