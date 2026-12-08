from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.auth import Usuario
from app.models.membresia import MembresiaUsuario
from app.schemas.membresia import MembresiaCreate, MembresiaOut

router = APIRouter(prefix="/membresia", tags=["Membresía y Control de Ingreso"])


def _calcular_vencimiento_operativo(
    fecha_inicio: date,
    dias_operativos: int = 30,
    atiende_domingos: bool = False,
) -> date:
    """Avanza en el calendario contando los días operativos (omitiendo domingos si corresponde)."""
    actual = fecha_inicio
    contados = 1 if (atiende_domingos or actual.weekday() != 6) else 0

    while contados < dias_operativos:
        actual += timedelta(days=1)
        if atiende_domingos or actual.weekday() != 6:
            contados += 1

    return actual


def _serializar_membresia(m: MembresiaUsuario) -> MembresiaOut:
    hoy = date.today()
    ingresos = sorted(list(m.ingresos_registrados or []))
    consumidos = len(ingresos)
    restantes = max(0, m.dias_totales - consumidos)

    es_domingo = hoy.weekday() == 6 and not m.atiende_domingos
    ya_ingreso_hoy = hoy in ingresos
    vencida_fecha = hoy > m.fecha_vencimiento
    agotada_cupos = restantes == 0

    if agotada_cupos:
        estado = "agotada"
    elif vencida_fecha:
        estado = "vencida"
    elif restantes <= 5 or (m.fecha_vencimiento - hoy).days <= 5:
        estado = "por_vencer"
    else:
        estado = "activa"

    puede_ingresar = True
    motivo = None

    if es_domingo:
        puede_ingresar = False
        motivo = "Gimnasio cerrado · Domingos sin atención"
    elif ya_ingreso_hoy:
        puede_ingresar = False
        motivo = "Ingreso de hoy ya registrado"
    elif vencida_fecha:
        puede_ingresar = False
        motivo = "Membresía vencida · Renueva tu pase en recepción"
    elif agotada_cupos:
        puede_ingresar = False
        motivo = "Has completado los 30 ingresos de tu pase"

    return MembresiaOut(
        id=m.id,
        usuario_id=m.usuario_id,
        gimnasio_nombre=m.gimnasio_nombre,
        gimnasio_direccion=m.gimnasio_direccion,
        dias_totales=m.dias_totales,
        ingresos_consumidos=consumidos,
        ingresos_restantes=restantes,
        fecha_inicio=m.fecha_inicio,
        fecha_vencimiento=m.fecha_vencimiento,
        ingresos_registrados=ingresos,
        atiende_domingos=m.atiende_domingos,
        estado=estado,
        puede_ingresar_hoy=puede_ingresar,
        motivo_bloqueo=motivo,
    )


@router.post("/asignar", response_model=MembresiaOut, status_code=status.HTTP_201_CREATED)
def asignar_o_renovar_membresia(
    payload: MembresiaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    objetivo_id = payload.usuario_id or current_user.id
    inicio = payload.fecha_inicio or date.today()
    vencimiento = _calcular_vencimiento_operativo(
        fecha_inicio=inicio,
        dias_operativos=payload.dias_totales,
        atiende_domingos=payload.atiende_domingos,
    )

    db.query(MembresiaUsuario).filter(
        MembresiaUsuario.usuario_id == objetivo_id,
        MembresiaUsuario.activa.is_(True),
    ).update({"activa": False})

    nueva = MembresiaUsuario(
        usuario_id=objetivo_id,
        gimnasio_nombre=payload.gimnasio_nombre,
        gimnasio_direccion=payload.gimnasio_direccion,
        dias_totales=payload.dias_totales,
        fecha_inicio=inicio,
        fecha_vencimiento=vencimiento,
        ingresos_registrados=[],
        atiende_domingos=payload.atiende_domingos,
        activa=True,
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return _serializar_membresia(nueva)


@router.get("/activa", response_model=MembresiaOut)
def obtener_membresia_activa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    membresia = (
        db.query(MembresiaUsuario)
        .filter(MembresiaUsuario.usuario_id == current_user.id, MembresiaUsuario.activa.is_(True))
        .first()
    )
    if not membresia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tienes una membresía activa registrada.",
        )
    return _serializar_membresia(membresia)


@router.post("/check-in", response_model=MembresiaOut)
def registrar_ingreso_hoy(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    membresia = (
        db.query(MembresiaUsuario)
        .filter(MembresiaUsuario.usuario_id == current_user.id, MembresiaUsuario.activa.is_(True))
        .first()
    )
    if not membresia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tienes una membresía activa.",
        )

    estado_actual = _serializar_membresia(membresia)
    if not estado_actual.puede_ingresar_hoy:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=estado_actual.motivo_bloqueo or "No es posible registrar ingreso hoy.",
        )

    hoy = date.today()
    lista_actualizada = list(membresia.ingresos_registrados or [])
    lista_actualizada.append(hoy)
    membresia.ingresos_registrados = lista_actualizada

    db.commit()
    db.refresh(membresia)
    return _serializar_membresia(membresia)