from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_permission
from app.models.anamnesis import AnamnesisUsuario
from app.models.auth import Usuario
from app.models.ejercicio import Ejercicio
from app.models.entrenamiento import Rutina, RutinaEjercicio
from app.routers.membresia import require_membresia_activa  
from app.schemas.rutina import EjercicioResumenOut, RutinaEjercicioOut, RutinaOut
from app.services.routine_generator import (
    detectar_superseries_por_tiempo,
    generar_rutina_personalizada,
    obtener_alternativas_ejercicio,
)

# Protege automáticamente todos los endpoints de este router con membresía activa
router = APIRouter(
    prefix="/rutinas",
    tags=["Rutinas"],
    dependencies=[Depends(require_membresia_activa)],
)


class ReemplazarEjercicioIn(BaseModel):
    nuevo_ejercicio_id: int


def _obtener_ultima_anamnesis(db: Session, usuario_id: int) -> AnamnesisUsuario | None:
    return (
        db.query(AnamnesisUsuario)
        .filter(AnamnesisUsuario.usuario_id == usuario_id)
        .order_by(AnamnesisUsuario.id.desc())
        .first()
    )


def _serializar_rutina_con_alternativas(
    db: Session,
    rutina: Rutina,
    zonas_lesion: list[str] | None = None,
    equipamiento: str = "gimnasio_completo",
    nivel_id: str = "principiante",
) -> RutinaOut:
    detalles_ordenados = sorted(
        rutina.ejercicios,
        key=lambda d: (d.dia_numero, d.orden),
    )

    # Agrupar IDs por día para no sugerir como alternativa un ejercicio que ya toca ese mismo día
    ids_por_dia: dict[int, set[int]] = {}
    for d in detalles_ordenados:
        ids_por_dia.setdefault(d.dia_numero, set()).add(d.ejercicio_id)

    ejercicios_out: list[RutinaEjercicioOut] = []
    for detalle in detalles_ordenados:
        alternativas_db = obtener_alternativas_ejercicio(
            db=db,
            ejercicio_base=detalle.ejercicio,
            zonas_lesion=zonas_lesion,
            equipamiento=equipamiento,
            nivel_id=nivel_id,
            excluir_ids=ids_por_dia.get(detalle.dia_numero, set()),
            limite=2,
        )

        ejercicios_out.append(
            RutinaEjercicioOut(
                id=detalle.id,
                dia_numero=detalle.dia_numero,
                orden=detalle.orden,
                series_objetivo=detalle.series_objetivo,
                reps_min=detalle.reps_min,
                reps_max=detalle.reps_max,
                rir_objetivo=detalle.rir_objetivo,
                tempo=detalle.tempo,
                descanso_segundos=detalle.descanso_segundos,
                notas_tecnicas=detalle.notas_tecnicas,
                ejercicio=EjercicioResumenOut.model_validate(detalle.ejercicio),
                alternativas=[
                    EjercicioResumenOut.model_validate(alt) for alt in alternativas_db
                ],
            )
        )

    return RutinaOut(
        id=rutina.id,
        usuario_id=rutina.usuario_id,
        nombre=rutina.nombre,
        split_tipo=rutina.split_tipo,
        activa=rutina.activa,
        fecha_creacion=rutina.fecha_creacion,
        ejercicios=ejercicios_out,
    )


@router.post("/generar", response_model=RutinaOut, status_code=status.HTTP_201_CREATED)
def generar_mi_rutina(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("rutinas.generar")),
):
    anamnesis = _obtener_ultima_anamnesis(db, current_user.id)
    if not anamnesis:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debes completar tu anamnesis antes de generar una rutina.",
        )

    rutina = generar_rutina_personalizada(db=db, anamnesis=anamnesis)

    rutina_cargada = (
        db.query(Rutina)
        .options(joinedload(Rutina.ejercicios).joinedload(RutinaEjercicio.ejercicio))
        .filter(Rutina.id == rutina.id)
        .first()
    )

    return _serializar_rutina_con_alternativas(
        db=db,
        rutina=rutina_cargada,
        zonas_lesion=anamnesis.zonas_lesion,
        equipamiento=anamnesis.equipamiento_disponible or "gimnasio_completo",
        nivel_id=anamnesis.nivel_id or "principiante",
    )


@router.get("/activa", response_model=RutinaOut)
def obtener_rutina_activa(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    rutina = (
        db.query(Rutina)
        .options(joinedload(Rutina.ejercicios).joinedload(RutinaEjercicio.ejercicio))
        .filter(Rutina.usuario_id == current_user.id, Rutina.activa.is_(True))
        .first()
    )
    if not rutina:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tienes una rutina activa asignada.",
        )

    anamnesis = _obtener_ultima_anamnesis(db, current_user.id)

    return _serializar_rutina_con_alternativas(
        db=db,
        rutina=rutina,
        zonas_lesion=anamnesis.zonas_lesion if anamnesis else None,
        equipamiento=(
            anamnesis.equipamiento_disponible
            if anamnesis and anamnesis.equipamiento_disponible
            else "gimnasio_completo"
        ),
        nivel_id=(
            anamnesis.nivel_id
            if anamnesis and anamnesis.nivel_id
            else "principiante"
        ),
    )


@router.patch(
    "/{rutina_id}/ejercicios/{rutina_ejercicio_id}/reemplazar",
    response_model=RutinaOut,
)
def reemplazar_ejercicio_en_rutina(
    rutina_id: int,
    rutina_ejercicio_id: int,
    payload: ReemplazarEjercicioIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    # 1. Buscar la rutina verificando que pertenezca al usuario autenticado
    rutina = (
        db.query(Rutina)
        .filter(Rutina.id == rutina_id, Rutina.usuario_id == current_user.id)
        .first()
    )
    if not rutina:
        raise HTTPException(status_code=404, detail="Rutina no encontrada")

    # 2. Buscar el detalle (fila en rutina_ejercicios)
    detalle = (
        db.query(RutinaEjercicio)
        .filter(
            RutinaEjercicio.id == rutina_ejercicio_id,
            RutinaEjercicio.rutina_id == rutina_id,
        )
        .first()
    )
    if not detalle:
        raise HTTPException(
            status_code=404,
            detail="El ejercicio no existe en esta rutina",
        )

    # 3. Verificar que el nuevo ejercicio exista y esté activo
    nuevo = (
        db.query(Ejercicio)
        .filter(Ejercicio.id == payload.nuevo_ejercicio_id, Ejercicio.activo.is_(True))
        .first()
    )
    if not nuevo:
        raise HTTPException(
            status_code=404,
            detail="El ejercicio de reemplazo no existe o está inactivo",
        )

    # 4. Evitar duplicar un ejercicio que ya está en el mismo día
    ya_existe_en_dia = (
        db.query(RutinaEjercicio)
        .filter(
            RutinaEjercicio.rutina_id == rutina_id,
            RutinaEjercicio.dia_numero == detalle.dia_numero,
            RutinaEjercicio.ejercicio_id == nuevo.id,
            RutinaEjercicio.id != detalle.id,
        )
        .first()
    )
    if ya_existe_en_dia:
        raise HTTPException(
            status_code=400,
            detail="Ese ejercicio ya está programado en este mismo día",
        )

    # 5. Guardar el reemplazo y recargar la rutina con sus relaciones actualizadas
    detalle.ejercicio_id = nuevo.id
    db.commit()

    rutina_actualizada = (
        db.query(Rutina)
        .options(joinedload(Rutina.ejercicios).joinedload(RutinaEjercicio.ejercicio))
        .filter(Rutina.id == rutina_id)
        .first()
    )

    # 6. Obtener la última anamnesis para recalcular alternativas coherentes
    anamnesis = _obtener_ultima_anamnesis(db, rutina_actualizada.usuario_id)

    # 7. Devolver la rutina completa actualizada (lista para refrescar la UI)
    return _serializar_rutina_con_alternativas(
        db=db,
        rutina=rutina_actualizada,
        zonas_lesion=anamnesis.zonas_lesion if anamnesis else None,
        equipamiento=(
            anamnesis.equipamiento_disponible
            if anamnesis and anamnesis.equipamiento_disponible
            else "gimnasio_completo"
        ),
        nivel_id=(
            anamnesis.nivel_id
            if anamnesis and anamnesis.nivel_id
            else "principiante"
        ),
    )


@router.get("/{rutina_id}/dias/{dia_numero}/modo-hoy")
def obtener_dia_modo_hoy(
    rutina_id: int,
    dia_numero: int,
    minutos_hoy: int = Query(..., ge=20, le=120, description="Minutos disponibles solo para hoy"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """
    Ajusta temporalmente la sesión de un día para encajar en `minutos_hoy`
    sin modificar la rutina base ni la anamnesis en la base de datos.
    """
    rutina = (
        db.query(Rutina)
        .options(joinedload(Rutina.ejercicios).joinedload(RutinaEjercicio.ejercicio))
        .filter(Rutina.id == rutina_id, Rutina.usuario_id == current_user.id)
        .first()
    )
    if not rutina:
        raise HTTPException(status_code=404, detail="Rutina no encontrada")

    detalles_dia = sorted(
        [d for d in rutina.ejercicios if d.dia_numero == dia_numero],
        key=lambda d: d.orden,
    )
    if not detalles_dia:
        raise HTTPException(status_code=404, detail="No hay ejercicios para ese día")

    anamnesis = _obtener_ultima_anamnesis(db, current_user.id)
    objetivo = anamnesis.objetivo_principal if anamnesis else "hipertrofia"

    # Si tiene <= 40 min hoy, recorta 1 serie por ejercicio (mínimo 2) y activa superseries
    recorte_series = 1 if minutos_hoy <= 40 else 0
    pares_ej = [
        (d.ejercicio, max(2, d.series_objetivo - recorte_series))
        for d in detalles_dia
    ]
    superseries = detectar_superseries_por_tiempo(
        ejercicios_dia=pares_ej,
        minutos_sesion=minutos_hoy,
        objetivo=objetivo,
    )

    ejercicios_ajustados = []
    for idx, (detalle, (ej, series_hoy)) in enumerate(zip(detalles_dia, pares_ej)):
        etiqueta_ss = superseries.get(idx)
        descanso_hoy = min(detalle.descanso_segundos, 60 if minutos_hoy <= 35 else 90)
        nota = detalle.notas_tecnicas or ""

        if etiqueta_ss:
            nota = f"[Superserie {etiqueta_ss}] " + nota
            if etiqueta_ss.endswith("1"):
                descanso_hoy = 30

        ejercicios_ajustados.append(
            {
                "id": detalle.id,
                "orden": detalle.orden,
                "ejercicio_id": ej.id,
                "nombre": ej.nombre,
                "grupo_muscular": ej.grupo_muscular,
                "series_objetivo": series_hoy,
                "reps_min": detalle.reps_min,
                "reps_max": detalle.reps_max,
                "descanso_segundos": descanso_hoy,
                "superserie": etiqueta_ss,
                "notas_tecnicas": nota,
            }
        )

    return {
        "rutina_id": rutina.id,
        "dia_numero": dia_numero,
        "minutos_hoy": minutos_hoy,
        "modo_temporal": True,
        "ejercicios": ejercicios_ajustados,
    }