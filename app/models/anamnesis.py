from datetime import date, datetime
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import relationship
from app.core.database import Base


class NivelExperiencia(Base):
    __tablename__ = "niveles_experiencia"

    id = Column(String(30), primary_key=True)  # principiante | intermedio | avanzado
    nombre = Column(String(50), nullable=False)
    descripcion_criterios = Column(Text, nullable=False)
    series_semanales_min = Column(Integer, nullable=False)
    series_semanales_max = Column(Integer, nullable=False)

    anamnesis_usuarios = relationship("AnamnesisUsuario", back_populates="nivel")


class AnamnesisUsuario(Base):
    __tablename__ = "anamnesis_usuarios"

    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    # Paso 1: Biometría y actividad
    fecha_nacimiento = Column(Date, nullable=False)
    sexo_biologico = Column(String(1), nullable=False)  # M | F
    peso_inicial_kg = Column(Numeric(5, 2), nullable=False)
    estatura_cm = Column(Numeric(5, 2), nullable=False)
    actividad_laboral = Column(String(30), nullable=False)  # sedentario | ligero | moderado_intenso
    # Paso 2: Seguridad y aparato locomotor
    parq_apto = Column(Boolean, nullable=False)
    zonas_lesion = Column(ARRAY(String), default=list)
    # Paso 3: Experiencia deportiva
    experiencia_previa_fuerza = Column(Boolean, nullable=False)
    nivel_id = Column(String(30), ForeignKey("niveles_experiencia.id"), nullable=False)
    # Paso 4: Objetivo y disponibilidad
    objetivo_principal = Column(String(30), nullable=False)  # hipertrofia | perdida_grasa | fuerza | salud
    dias_semana = Column(Integer, nullable=False)
    minutos_por_sesion = Column(Integer, nullable=False)
    equipamiento_disponible = Column(String(40), nullable=False)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    usuario = relationship("Usuario", back_populates="anamnesis")
    nivel = relationship("NivelExperiencia", back_populates="anamnesis_usuarios")


class EvaluacionCorporal(Base):
    __tablename__ = "evaluaciones_corporales"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    fecha_medicion = Column(Date, default=date.today, nullable=False)
    peso_kg = Column(Numeric(5, 2), nullable=False)
    cintura_cm = Column(Numeric(5, 2), nullable=True)
    cadera_cm = Column(Numeric(5, 2), nullable=True)
    brazo_cm = Column(Numeric(5, 2), nullable=True)
    muslo_cm = Column(Numeric(5, 2), nullable=True)
    notas = Column(Text, nullable=True)

    usuario = relationship("Usuario", back_populates="evaluaciones")