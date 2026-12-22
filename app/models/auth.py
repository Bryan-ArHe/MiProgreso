import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.core.database import Base


class Rol(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(50), unique=True, nullable=False)  # admin | entrenador | cliente
    descripcion = Column(Text, nullable=True)

    usuarios = relationship("Usuario", back_populates="rol")
    permisos = relationship("Permiso", secondary="rol_permisos", back_populates="roles")


class Permiso(Base):
    __tablename__ = "permisos"

    id = Column(Integer, primary_key=True, index=True)
    codigo = Column(String(100), unique=True, nullable=False)  # ej. ejercicios.crear
    descripcion = Column(Text, nullable=True)

    roles = relationship("Rol", secondary="rol_permisos", back_populates="permisos")


class RolPermiso(Base):
    __tablename__ = "rol_permisos"

    rol_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permiso_id = Column(Integer, ForeignKey("permisos.id", ondelete="CASCADE"), primary_key=True)


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rol_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    nombres = Column(String(100), nullable=False)
    apellidos = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    telefono = Column(String(20), nullable=True, index=True)
    password_hash = Column(String(255), nullable=False)
    activo = Column(Boolean, default=True, nullable=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow, nullable=False)

    rol = relationship("Rol", back_populates="usuarios")
    anamnesis = relationship("AnamnesisUsuario", back_populates="usuario", uselist=False, cascade="all, delete-orphan")
    evaluaciones = relationship("EvaluacionCorporal", back_populates="usuario", cascade="all, delete-orphan")
    rutinas = relationship("Rutina", foreign_keys="[Rutina.usuario_id]", back_populates="usuario")
    sesiones = relationship("SesionEntrenamiento", back_populates="usuario")