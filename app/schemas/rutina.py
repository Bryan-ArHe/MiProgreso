from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class EjercicioResumenOut(BaseModel):
    id: int
    nombre: str
    grupo_muscular: str
    mecanica: str
    equipo_requerido: str | None
    gif_url: str | None

    model_config = {"from_attributes": True}


class RutinaEjercicioOut(BaseModel):
    id: int
    dia_numero: int
    orden: int
    series_objetivo: int
    reps_min: int
    reps_max: int
    rir_objetivo: int
    tempo: str | None
    descanso_segundos: int
    notas_tecnicas: str | None
    ejercicio: EjercicioResumenOut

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