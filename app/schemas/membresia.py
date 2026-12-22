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
    metodo_pago: str = Field(default="efectivo", pattern="^(efectivo|qr)$")
    monto: int = Field(default=0, ge=0)


class AlumnoAdminItemOut(BaseModel):
    usuario_id: UUID
    nombre_completo: str
    email: str
    telefono: str | None = None
    estado: str  # activa | por_vencer | vencida | agotada | sin_membresia
    ingresos_consumidos: int = 0
    ingresos_restantes: int = 0
    dias_totales: int = 30
    fecha_inicio: date | None = None
    fecha_vencimiento: date | None = None
    ingresos_registrados: list[date] = Field(default_factory=list)
    metodo_pago: str | None = None
    monto: int | None = None
    dias_restantes: int | None = None
    ultimo_ingreso: date | None = None
    dias_sin_asistir: int | None = None
    es_inactivo: bool = False


class PanelDuenoOut(BaseModel):
    total_activos: int
    total_por_vencer: int
    total_sin_membresia: int
    total_vencidos: int = 0
    total_inactivos: int = 0
    ingresos_hoy: int
    alumnos: list[AlumnoAdminItemOut]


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
    metodo_pago: str | None = None
    monto: int | None = None
    estado: str                   # activa | por_vencer | vencida | agotada
    puede_ingresar_hoy: bool
    motivo_bloqueo: str | None = None

    model_config = {"from_attributes": True}