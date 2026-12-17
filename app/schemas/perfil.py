from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, Field


class PerfilUpdateIn(BaseModel):
    nombres: str | None = Field(default=None, min_length=2, max_length=100)
    apellidos: str | None = Field(default=None, min_length=2, max_length=100)


class CambioPasswordIn(BaseModel):
    password_actual: str = Field(..., min_length=1)
    password_nueva: str = Field(..., min_length=6, max_length=128)


class PerfilResumenAnamnesisOut(BaseModel):
    objetivo_principal: str | None = None
    nivel_id: str | None = None
    dias_semana: int | None = None
    minutos_por_sesion: int | None = None
    equipamiento_disponible: str | None = None
    zonas_lesion: list[str] = []

    class Config:
        from_attributes = True


class PerfilResumenMembresiaOut(BaseModel):
    gimnasio_nombre: str
    activa: bool
    dias_totales: int
    dias_usados: int
    dias_restantes: int
    fecha_inicio: date
    fecha_vencimiento: date
    metodo_pago: str
    monto: int


class PerfilOut(BaseModel):
    id: UUID
    nombres: str
    apellidos: str
    email: str
    rol: str
    activo: bool
    fecha_creacion: datetime

    anamnesis: PerfilResumenAnamnesisOut | None = None
    tiene_rutina_activa: bool = False
    nombre_rutina_activa: str | None = None
    membresia: PerfilResumenMembresiaOut | None = None

    class Config:
        from_attributes = True

class PreferenciasEntrenamientoIn(BaseModel):
    dias_semana: int | None = Field(default=None, ge=2, le=6)
    minutos_por_sesion: int | None = Field(default=None, ge=20, le=180)
    regenerar_rutina: bool = False