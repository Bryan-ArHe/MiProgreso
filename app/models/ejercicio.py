from sqlalchemy import Boolean, Column, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from app.core.database import Base


class Ejercicio(Base):
    __tablename__ = "ejercicios"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(150), unique=True, index=True, nullable=False)
    nombre = Column(String(150), nullable=False)
    grupo_muscular = Column(String(60), index=True, nullable=False)   # Trabajo directo (1.0)
    zona_cuerpo = Column(String(60), nullable=False)
    patron_movimiento = Column(String(60), index=True, nullable=False, default="general")
    mecanica = Column(String(20), nullable=False)                     # multiarticular | analitico
    equipo_requerido = Column(String(60), nullable=True)
    nivel_recomendado = Column(String(30), nullable=True)
    prioridad_gym = Column(Integer, default=2, nullable=False)        # 1: Básico Gym, 2: Accesorio, 3: Peso corporal/Otro
    musculos_secundarios = Column(ARRAY(String), default=list)        # Trabajo indirecto (0.5)
    zonas_estres_articular = Column(ARRAY(String), default=list)      # Cruce vs zonas_lesion
    biomecanica = Column(Text, nullable=True)
    instrucciones = Column(ARRAY(Text), default=list)                 # cues_tecnicos
    errores_comunes = Column(ARRAY(Text), default=list)
    gif_url = Column(Text, nullable=True)
    activo = Column(Boolean, default=True, nullable=False)