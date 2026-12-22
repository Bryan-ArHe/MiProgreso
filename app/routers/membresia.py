from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_role
from app.models.auth import Usuario
from app.models.membresia import MembresiaUsuario
from app.schemas.membresia import (
    AlumnoAdminItemOut,
    MembresiaCreate,
    MembresiaOut,
    PanelDuenoOut,
)

router = APIRouter(prefix="/membresia", tags=["Membresía y Control de Ingreso"])

BOLIVIA_TZ = timezone(timedelta(hours=-4))
FiltroPanel = Literal["todos", "pendientes", "activos", "por_vencer", "vencidos", "inactivos"]


def _hoy_local() -> date:
    """Fecha actual en Bolivia (UTC-4) para evitar desfases cuando el servidor corre en UTC."""
    return datetime.now(BOLIVIA_TZ).date()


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
    hoy = _hoy_local()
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
        motivo = f"Has completado los {m.dias_totales} ingresos de tu pase"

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


def require_membresia_activa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
) -> MembresiaOut | None:
    """
    Dependencia para proteger endpoints de entrenamiento/rutinas.
    Admin y entrenador pasan libremente. Clientes requieren pase 'activa' o 'por_vencer'.
    """
    rol_nombre = (current_user.rol.nombre if getattr(current_user, "rol", None) else "").lower()
    if rol_nombre in {"admin", "entrenador"}:
        return None

    membresia = (
        db.query(MembresiaUsuario)
        .filter(
            MembresiaUsuario.usuario_id == current_user.id,
            MembresiaUsuario.activa.is_(True),
        )
        .first()
    )
    if not membresia:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "codigo": "sin_membresia",
                "mensaje": "Tu cuenta está pendiente de activación en recepción.",
            },
        )

    data = _serializar_membresia(membresia)
    if data.estado in {"vencida", "agotada"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "codigo": data.estado,
                "mensaje": data.motivo_bloqueo or "Tu membresía ha vencido. Renueva tu pase en recepción.",
            },
        )

    return data


@router.post("/asignar", response_model=MembresiaOut, status_code=status.HTTP_201_CREATED)
def asignar_o_renovar_membresia(
    payload: MembresiaCreate,
    forzar: bool = Query(False, description="Sobrescribir incluso si ya tiene membresía activa vigente"),
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_role("admin")),
):
    alumno = db.query(Usuario).filter(Usuario.id == payload.usuario_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Alumno no encontrado.")

    actual = (
        db.query(MembresiaUsuario)
        .filter(
            MembresiaUsuario.usuario_id == payload.usuario_id,
            MembresiaUsuario.activa.is_(True),
        )
        .first()
    )
    if actual and not forzar:
        estado_actual = _serializar_membresia(actual).estado
        if estado_actual == "activa":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El alumno ya tiene una membresía activa vigente.",
            )

    inicio = payload.fecha_inicio or _hoy_local()
    vencimiento = _calcular_vencimiento_operativo(
        fecha_inicio=inicio,
        dias_operativos=payload.dias_totales,
        atiende_domingos=payload.atiende_domingos,
    )

    db.query(MembresiaUsuario).filter(
        MembresiaUsuario.usuario_id == payload.usuario_id,
        MembresiaUsuario.activa.is_(True),
    ).update({"activa": False})

    nueva = MembresiaUsuario(
        usuario_id=payload.usuario_id,
        gimnasio_nombre=payload.gimnasio_nombre,
        gimnasio_direccion=payload.gimnasio_direccion,
        dias_totales=payload.dias_totales,
        fecha_inicio=inicio,
        fecha_vencimiento=vencimiento,
        ingresos_registrados=[],
        atiende_domingos=payload.atiende_domingos,
        metodo_pago=payload.metodo_pago,
        monto=payload.monto,
        activa=True,
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return _serializar_membresia(nueva)


@router.get("/admin/panel", response_model=PanelDuenoOut)
def obtener_panel_dueno(
    filtro: FiltroPanel = Query("todos"),
    q: str = Query("", description="Buscar por nombre, apellido, correo o teléfono"),
    dias_inactividad: int = Query(7, ge=3, le=30),
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_role("admin")),
):
    hoy = _hoy_local()
    termino = q.strip().lower()

    clientes = (
        db.query(Usuario)
        .join(Usuario.rol)
        .filter(Usuario.rol.has(nombre="cliente"), Usuario.activo.is_(True))
        .order_by(Usuario.fecha_creacion.desc())
        .all()
    )

    # Una sola consulta para todas las membresías activas (evita N+1)
    membresias_activas = (
        db.query(MembresiaUsuario)
        .filter(MembresiaUsuario.activa.is_(True))
        .order_by(MembresiaUsuario.fecha_inicio.desc(), MembresiaUsuario.id.desc())
        .all()
    )
    membresia_por_usuario: dict[int, MembresiaUsuario] = {}
    for m in membresias_activas:
        if m.usuario_id not in membresia_por_usuario:
            membresia_por_usuario[m.usuario_id] = m

    activos = 0
    por_vencer = 0
    sin_membresia = 0
    vencidos = 0
    inactivos = 0
    ingresos_hoy = 0
    items: list[AlumnoAdminItemOut] = []

    for c in clientes:
        m = membresia_por_usuario.get(c.id)
        nombre = f"{c.nombres} {c.apellidos}".strip()
        telefono = getattr(c, "telefono", None)

        if not m:
            sin_membresia += 1
            coincide_filtro = filtro in {"todos", "pendientes"}
            coincide_busqueda = not termino or termino in f"{nombre} {c.email} {telefono or ''}".lower()
            if coincide_filtro and coincide_busqueda:
                items.append(
                    AlumnoAdminItemOut(
                        usuario_id=c.id,
                        nombre_completo=nombre,
                        email=c.email,
                        telefono=telefono,
                        estado="sin_membresia",
                    )
                )
            continue

        data = _serializar_membresia(m)
        es_vigente = data.estado in {"activa", "por_vencer"}
        es_vencido = data.estado in {"vencida", "agotada"}

        ultimo_ingreso = data.ingresos_registrados[-1] if data.ingresos_registrados else None
        referencia_asistencia = ultimo_ingreso or data.fecha_inicio
        dias_sin_asistir = max(0, (hoy - referencia_asistencia).days) if referencia_asistencia else 0
        es_inactivo = es_vigente and dias_sin_asistir >= dias_inactividad
        dias_restantes = (data.fecha_vencimiento - hoy).days

        # Conteos globales (siempre reflejan el gimnasio completo para los badges de pestañas)
        if hoy in data.ingresos_registrados:
            ingresos_hoy += 1
        if es_vigente:
            activos += 1
        if data.estado == "por_vencer":
            por_vencer += 1
        if es_vencido:
            vencidos += 1
        if es_inactivo:
            inactivos += 1

        # Aplicar filtro de pestaña
        if filtro == "pendientes":
            continue
        if filtro == "activos" and not es_vigente:
            continue
        if filtro == "por_vencer" and data.estado != "por_vencer":
            continue
        if filtro == "vencidos" and not es_vencido:
            continue
        if filtro == "inactivos" and not es_inactivo:
            continue

        # Aplicar búsqueda
        if termino and termino not in f"{nombre} {c.email} {telefono or ''}".lower():
            continue

        items.append(
            AlumnoAdminItemOut(
                usuario_id=c.id,
                nombre_completo=nombre,
                email=c.email,
                telefono=telefono,
                estado=data.estado,
                ingresos_consumidos=data.ingresos_consumidos,
                ingresos_restantes=data.ingresos_restantes,
                dias_totales=data.dias_totales,
                fecha_inicio=data.fecha_inicio,
                fecha_vencimiento=data.fecha_vencimiento,
                dias_restantes=dias_restantes,
                ultimo_ingreso=ultimo_ingreso,
                dias_sin_asistir=dias_sin_asistir,
                es_inactivo=es_inactivo,
                metodo_pago=m.metodo_pago,
            )
        )

    return PanelDuenoOut(
        total_activos=activos,
        total_por_vencer=por_vencer,
        total_sin_membresia=sin_membresia,
        total_vencidos=vencidos,
        total_inactivos=inactivos,
        ingresos_hoy=ingresos_hoy,
        alumnos=items,
    )


@router.get("/activa", response_model=MembresiaOut)
def obtener_membresia_activa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    membresia = (
        db.query(MembresiaUsuario)
        .filter(
            MembresiaUsuario.usuario_id == current_user.id,
            MembresiaUsuario.activa.is_(True),
        )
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
        .filter(
            MembresiaUsuario.usuario_id == current_user.id,
            MembresiaUsuario.activa.is_(True),
        )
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

    hoy = _hoy_local()
    lista_actualizada = list(membresia.ingresos_registrados or [])
    lista_actualizada.append(hoy)
    membresia.ingresos_registrados = lista_actualizada

    db.commit()
    db.refresh(membresia)
    return _serializar_membresia(membresia)