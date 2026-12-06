from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class AnamnesisCreate(BaseModel):
    # Paso 1: Biometría y actividad
    fecha_nacimiento: date
    sexo_biologico: Literal["M", "F"]
    peso_inicial_kg: float = Field(..., gt=25, lt=350)
    estatura_cm: float = Field(..., gt=100, lt=250)
    actividad_laboral: Literal["sedentario", "ligero", "moderado_intenso"]

    # Paso 2: Seguridad y aparato locomotor
    parq_apto: bool
    zonas_lesion: list[str] = Field(default_factory=list)

    # Paso 3: Experiencia deportiva
    experiencia_previa_fuerza: bool
    nivel_id: Literal["principiante", "intermedio", "avanzado"]

    # Paso 4: Objetivo y disponibilidad
    objetivo_principal: Literal["hipertrofia", "perdida_grasa", "fuerza", "salud"]
    dias_semana: int = Field(..., ge=2, le=6)
    minutos_por_sesion: int = Field(..., ge=30, le=180)
    equipamiento_disponible: str = Field(..., min_length=2, max_length=40)


class AnamnesisOut(AnamnesisCreate):
    usuario_id: UUID
    fecha_actualizacion: datetime

    model_config = {"from_attributes": True}