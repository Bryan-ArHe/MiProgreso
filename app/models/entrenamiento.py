from datetime import date, datetime
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.core.database import Base


class Rutina(Base):
    __tablename__ = "rutinas"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    creado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)
    nombre = Column(String(120), nullable=False)
    split_tipo = Column(String(30), nullable=False)  # full_body | torso_pierna | ppl
    activa = Column(Boolean, default=True, nullable=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow, nullable=False)

    usuario = relationship("Usuario", foreign_keys=[usuario_id], back_populates="rutinas")
    ejercicios = relationship("RutinaEjercicio", back_populates="rutina", cascade="all, delete-orphan")
    sesiones = relationship("SesionEntrenamiento", back_populates="rutina")


class RutinaEjercicio(Base):
    __tablename__ = "rutina_ejercicios"

    id = Column(Integer, primary_key=True, index=True)
    rutina_id = Column(Integer, ForeignKey("rutinas.id", ondelete="CASCADE"), nullable=False)
    ejercicio_id = Column(Integer, ForeignKey("ejercicios.id"), nullable=False)
    dia_numero = Column(Integer, nullable=False)
    orden = Column(Integer, nullable=False)
    series_objetivo = Column(Integer, nullable=False)
    reps_min = Column(Integer, nullable=False)
    reps_max = Column(Integer, nullable=False)
    rir_objetivo = Column(Integer, default=2, nullable=False)
    tempo = Column(String(20), default="2-0-X-0", nullable=True)
    descanso_segundos = Column(Integer, nullable=False)
    notas_tecnicas = Column(Text, nullable=True)

    rutina = relationship("Rutina", back_populates="ejercicios")
    ejercicio = relationship("Ejercicio")


class SesionEntrenamiento(Base):
    __tablename__ = "sesiones_entrenamiento"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    rutina_id = Column(Integer, ForeignKey("rutinas.id"), nullable=False)
    dia_numero = Column(Integer, nullable=False)
    fecha = Column(Date, default=date.today, nullable=False)
    duracion_minutos = Column(Integer, nullable=True)
    completada = Column(Boolean, default=False, nullable=False)

    usuario = relationship("Usuario", back_populates="sesiones")
    rutina = relationship("Rutina", back_populates="sesiones")
    series = relationship("RegistroSerie", back_populates="sesion", cascade="all, delete-orphan")


class RegistroSerie(Base):
    __tablename__ = "registro_series"

    id = Column(Integer, primary_key=True, index=True)
    sesion_id = Column(Integer, ForeignKey("sesiones_entrenamiento.id", ondelete="CASCADE"), nullable=False)
    ejercicio_id = Column(Integer, ForeignKey("ejercicios.id"), nullable=False)
    numero_serie = Column(Integer, nullable=False)
    es_efectiva = Column(Boolean, default=True, nullable=False)
    peso_kg = Column(Numeric(6, 2), nullable=False)
    repeticiones_reales = Column(Integer, nullable=False)
    rir_real = Column(Integer, nullable=True)
    subir_peso_proxima = Column(Boolean, default=False, nullable=False)

    sesion = relationship("SesionEntrenamiento", back_populates="series")
    ejercicio = relationship("Ejercicio")