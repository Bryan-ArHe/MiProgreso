import uuid
from datetime import date, datetime
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class MembresiaUsuario(Base):
    __tablename__ = "membresias_usuario"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    gimnasio_nombre = Column(String(120), default="Elevation Gym", nullable=False)
    gimnasio_direccion = Column(String(200), default="4° y 5° anillo Colorada · C/ Cunumisita", nullable=False)
    dias_totales = Column(Integer, default=30, nullable=False)
    fecha_inicio = Column(Date, default=date.today, nullable=False)
    fecha_vencimiento = Column(Date, nullable=False)
    ingresos_registrados = Column(ARRAY(Date), default=list, nullable=False)
    atiende_domingos = Column(Boolean, default=False, nullable=False)
    activa = Column(Boolean, default=True, nullable=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow, nullable=False)
    metodo_pago = Column(String(20), default="efectivo", nullable=False)  # efectivo | qr
    monto = Column(Integer, default=0, nullable=False)

    usuario = relationship("Usuario", backref="membresias")