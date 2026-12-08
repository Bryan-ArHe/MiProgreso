from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field


class EjercicioResumenOut(BaseModel):
    id: int
    nombre: str
    grupo_muscular: str
    patron_movimiento: str = "general"
    mecanica: str
    equipo_requerido: str | None = None
    musculos_secundarios: list[str] = Field(default_factory=list)
    biomecanica: str | None = None
    instrucciones: list[str] = Field(default_factory=list)
    errores_comunes: list[str] = Field(default_factory=list)
    gif_url: str | None = None

    model_config = {"from_attributes": True}


class RutinaEjercicioOut(BaseModel):
    id: int
    dia_numero: int
    orden: int
    series_objetivo: int
    reps_min: int
    reps_max: int
    rir_objetivo: int
    tempo: str | None = None
    descanso_segundos: int
    notas_tecnicas: str | None = None
    ejercicio: EjercicioResumenOut
    alternativas: list[EjercicioResumenOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class RutinaOut(BaseModel):
    id: int
    usuario_id: UUID
    nombre: str
    split_tipo: str
    activa: bool
    fecha_creacion: datetime
    ejercicios: list[RutinaEjercicioOut]

    model_config = {"from_attributes": True}