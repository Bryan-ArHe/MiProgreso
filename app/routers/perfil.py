from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, get_password_hash, verify_password  # Ajusta si tus helpers en security.py se llaman distinto
from app.models.anamnesis import AnamnesisUsuario
from app.models.auth import Usuario
from app.models.entrenamiento import Rutina
from app.models.membresia import MembresiaUsuario
from app.schemas.perfil import (
    CambioPasswordIn,
    PerfilOut,
    PerfilResumenAnamnesisOut,
    PerfilResumenMembresiaOut,
    PerfilUpdateIn,
    PreferenciasEntrenamientoIn,
)

from app.services.routine_generator import generar_rutina_personalizada

router = APIRouter(prefix="/perfil", tags=["Perfil"])



def _construir_perfil_out(db: Session, usuario: Usuario) -> PerfilOut:
    # 1. Anamnesis (relación uselist=False en Usuario)
    anamnesis = usuario.anamnesis or (
        db.query(AnamnesisUsuario)
        .filter(AnamnesisUsuario.usuario_id == usuario.id)
        .order_by(AnamnesisUsuario.id.desc())
        .first()
    )

    # 2. Rutina activa
    rutina_activa = (
        db.query(Rutina)
        .filter(Rutina.usuario_id == usuario.id, Rutina.activa.is_(True))
        .first()
    )

    # 3. Última membresía
    membresia = (
        db.query(MembresiaUsuario)
        .filter(MembresiaUsuario.usuario_id == usuario.id)
        .order_by(MembresiaUsuario.id.desc())
        .first()
    )

    membresia_out = None
    if membresia:
        dias_usados = len(membresia.ingresos_registrados or [])
        dias_restantes = max(0, membresia.dias_totales - dias_usados)
        membresia_activa = bool(membresia.activa and membresia.fecha_vencimiento >= date.today() and dias_restantes > 0)

        membresia_out = PerfilResumenMembresiaOut(
            gimnasio_nombre=membresia.gimnasio_nombre,
            activa=membresia_activa,
            dias_totales=membresia.dias_totales,
            dias_usados=dias_usados,
            dias_restantes=dias_restantes,
            fecha_inicio=membresia.fecha_inicio,
            fecha_vencimiento=membresia.fecha_vencimiento,
            metodo_pago=membresia.metodo_pago,
            monto=membresia.monto,
        )

    return PerfilOut(
        id=usuario.id,
        nombres=usuario.nombres,
        apellidos=usuario.apellidos,
        email=usuario.email,
        rol=usuario.rol.nombre if usuario.rol else "cliente",
        activo=usuario.activo,
        fecha_creacion=usuario.fecha_creacion,
        anamnesis=PerfilResumenAnamnesisOut.model_validate(anamnesis) if anamnesis else None,
        tiene_rutina_activa=rutina_activa is not None,
        nombre_rutina_activa=rutina_activa.nombre if rutina_activa else None,
        membresia=membresia_out,
    )


@router.get("/me", response_model=PerfilOut)
def obtener_mi_perfil(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Obtiene los datos completos del perfil del usuario autenticado."""
    return _construir_perfil_out(db, current_user)


@router.patch("/me", response_model=PerfilOut)
def actualizar_mi_perfil(
    payload: PerfilUpdateIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Actualiza nombres y/o apellidos del usuario."""
    datos = payload.model_dump(exclude_unset=True)
    if not datos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se enviaron campos para actualizar",
        )

    if "nombres" in datos and datos["nombres"] is not None:
        current_user.nombres = datos["nombres"].strip()
    if "apellidos" in datos and datos["apellidos"] is not None:
        current_user.apellidos = datos["apellidos"].strip()

    db.commit()
    db.refresh(current_user)
    return _construir_perfil_out(db, current_user)


@router.post("/me/password")
def cambiar_password(
    payload: CambioPasswordIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Permite al usuario cambiar su contraseña validando la actual."""
    if not verify_password(payload.password_actual, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual es incorrecta",
        )

    if payload.password_actual == payload.password_nueva:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser diferente a la actual",
        )

    current_user.password_hash = get_password_hash(payload.password_nueva)
    db.commit()

    return {"mensaje": "Contraseña actualizada correctamente"}

@router.patch("/me/preferencias")
def actualizar_preferencias_entrenamiento(
    payload: PreferenciasEntrenamientoIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    anamnesis = (
        db.query(AnamnesisUsuario)
        .filter(AnamnesisUsuario.usuario_id == current_user.id)
        .order_by(AnamnesisUsuario.usuario_id.desc())
        .first()
    )
    if not anamnesis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Primero debes completar tu anamnesis inicial",
        )

    cambio_estructural = False

    if payload.dias_semana is not None and payload.dias_semana != anamnesis.dias_semana:
        anamnesis.dias_semana = payload.dias_semana
        cambio_estructural = True

    if payload.minutos_por_sesion is not None and payload.minutos_por_sesion != anamnesis.minutos_por_sesion:
        anamnesis.minutos_por_sesion = payload.minutos_por_sesion
        cambio_estructural = True

    db.commit()
    db.refresh(anamnesis)

    nueva_rutina_id = None
    if payload.regenerar_rutina:
        nueva_rutina = generar_rutina_personalizada(
            db=db,
            anamnesis=anamnesis,
            creado_por_id=current_user.id,
        )
        nueva_rutina_id = nueva_rutina.id

    return {
        "mensaje": "Preferencias actualizadas correctamente",
        "dias_semana": anamnesis.dias_semana,
        "minutos_por_sesion": anamnesis.minutos_por_sesion,
        "requiere_regenerar": cambio_estructural and not payload.regenerar_rutina,
        "nueva_rutina_id": nueva_rutina_id,
    }