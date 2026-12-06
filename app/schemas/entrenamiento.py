from datetime import date
from pydantic import BaseModel, Field


class SerieCreate(BaseModel):
    ejercicio_id: int
    numero_serie: int = Field(..., ge=1)
    es_efectiva: bool = True
    peso_kg: float = Field(..., ge=0)
    repeticiones_reales: int = Field(..., ge=1)
    rir_real: int | None = Field(default=2, ge=0, le=5)


class SesionCreate(BaseModel):
    rutina_id: int
    dia_numero: int = Field(..., ge=1, le=6)
    fecha: date = Field(default_factory=date.today)
    duracion_minutos: int | None = Field(default=None, ge=5, le=240)
    completada: bool = True
    series: list[SerieCreate] = Field(..., min_length=1)


class SerieOut(BaseModel):
    id: int
    ejercicio_id: int
    numero_serie: int
    es_efectiva: bool
    peso_kg: float
    repeticiones_reales: int
    rir_real: int | None
    subir_peso_proxima: bool

    model_config = {"from_attributes": True}


class SesionOut(BaseModel):
    id: int
    rutina_id: int
    dia_numero: int
    fecha: date
    duracion_minutos: int | None
    completada: bool
    series: list[SerieOut]
    ejercicios_para_subir_peso: list[int] = []

    model_config = {"from_attributes": True}


class EvaluacionCreate(BaseModel):
    fecha_medicion: date = Field(default_factory=date.today)
    peso_kg: float = Field(..., gt=25, lt=350)
    cintura_cm: float | None = Field(default=None, gt=30, lt=250)
    cadera_cm: float | None = Field(default=None, gt=40, lt=250)
    brazo_cm: float | None = Field(default=None, gt=15, lt=80)
    muslo_cm: float | None = Field(default=None, gt=25, lt=120)
    notas: str | None = None


class EvaluacionOut(EvaluacionCreate):
    id: int

    model_config = {"from_attributes": True}


class ResumenProgresoOut(BaseModel):
    total_sesiones_completadas: int
    tonelaje_total_kg: float
    peso_inicial_kg: float | None
    peso_actual_kg: float | None
    diferencia_peso_kg: float | None
    evaluaciones: list[EvaluacionOut]