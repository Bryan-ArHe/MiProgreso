from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_role
from app.models.auth import Usuario
from app.models.membresia import MembresiaUsuario
from app.schemas.membresia import MembresiaCreate, MembresiaOut, AlumnoAdminItemOut, PanelDuenoOut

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
    _: Usuario = Depends(require_role("admin")),
):
    alumno = db.query(Usuario).filter(Usuario.id == payload.usuario_id).first()
    if not alumno:
        raise HTTPException(status_code=404, detail="Alumno no encontrado.")

    inicio = payload.fecha_inicio or date.today()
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
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_role("admin")),
):
    hoy = date.today()
    clientes = (
        db.query(Usuario)
        .join(Usuario.rol)
        .filter(Usuario.rol.has(nombre="cliente"), Usuario.activo.is_(True))
        .order_by(Usuario.fecha_creacion.desc())
        .all()
    )

    activos = 0
    por_vencer = 0
    sin_membresia = 0
    ingresos_hoy = 0
    items: list[AlumnoAdminItemOut] = []

    for c in clientes:
        m = (
            db.query(MembresiaUsuario)
            .filter(MembresiaUsuario.usuario_id == c.id, MembresiaUsuario.activa.is_(True))
            .first()
        )
        nombre = f"{c.nombres} {c.apellidos}".strip()

        if not m:
            sin_membresia += 1
            items.append(
                AlumnoAdminItemOut(
                    usuario_id=c.id,
                    nombre_completo=nombre,
                    email=c.email,
                    estado="sin_membresia",
                )
            )
            continue

        data = _serializar_membresia(m)
        if hoy in data.ingresos_registrados:
            ingresos_hoy += 1
        if data.estado == "activa":
            activos += 1
        elif data.estado == "por_vencer":
            activos += 1
            por_vencer += 1

        items.append(
            AlumnoAdminItemOut(
                usuario_id=c.id,
                nombre_completo=nombre,
                email=c.email,
                estado=data.estado,
                ingresos_consumidos=data.ingresos_consumidos,
                ingresos_restantes=data.ingresos_restantes,
                dias_totales=data.dias_totales,
                fecha_inicio=data.fecha_inicio,
                fecha_vencimiento=data.fecha_vencimiento,
                metodo_pago=m.metodo_pago,
            )
        )

    return PanelDuenoOut(
        total_activos=activos,
        total_por_vencer=por_vencer,
        total_sin_membresia=sin_membresia,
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