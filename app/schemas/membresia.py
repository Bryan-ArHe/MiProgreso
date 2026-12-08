from datetime import date
from uuid import UUID
from pydantic import BaseModel, Field


class MembresiaCreate(BaseModel):
    usuario_id: UUID | None = None
    gimnasio_nombre: str = "Elevation Gym"
    gimnasio_direccion: str = "4° y 5° anillo Colorada · C/ Cunumisita"
    dias_totales: int = Field(default=30, ge=1, le=365)
    fecha_inicio: date | None = None
    atiende_domingos: bool = False


class MembresiaOut(BaseModel):
    id: int
    usuario_id: UUID
    gimnasio_nombre: str
    gimnasio_direccion: str
    dias_totales: int
    ingresos_consumidos: int
    ingresos_restantes: int
    fecha_inicio: date
    fecha_vencimiento: date
    ingresos_registrados: list[date]
    atiende_domingos: bool
    estado: str                   # activa | por_vencer | vencida | agotada
    puede_ingresar_hoy: bool
    motivo_bloqueo: str | None = None

    model_config = {"from_attributes": True}