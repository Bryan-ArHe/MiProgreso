from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_permission
from app.models.anamnesis import EvaluacionCorporal
from app.models.auth import Usuario
from app.models.entrenamiento import (
    RegistroSerie,
    Rutina,
    RutinaEjercicio,
    SesionEntrenamiento,
)
from app.schemas.entrenamiento import (
    EvaluacionCreate,
    EvaluacionOut,
    ResumenProgresoOut,
    SesionCreate,
    SesionOut,
)

router = APIRouter(tags=["Sesiones y Progreso"])


@router.post("/sesiones/", response_model=SesionOut, status_code=status.HTTP_201_CREATED)
def registrar_sesion_entrenamiento(
    datos: SesionCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("sesiones.registrar")),
):
    rutina = (
        db.query(Rutina)
        .filter(Rutina.id == datos.rutina_id, Rutina.usuario_id == current_user.id)
        .first()
    )
    if not rutina:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rutina no encontrada para este usuario.",
        )

    # Obtener metas prescritas por ejercicio para evaluar Doble Progresión
    prescripciones = {
        re.ejercicio_id: re
        for re in db.query(RutinaEjercicio)
        .filter(
            RutinaEjercicio.rutina_id == rutina.id,
            RutinaEjercicio.dia_numero == datos.dia_numero,
        )
        .all()
    }

    # Agrupar series efectivas por ejercicio para verificar si alcanzó reps_max en todas
    series_por_ejercicio: dict[int, list] = defaultdict(list)
    for s in datos.series:
        if s.es_efectiva:
            series_por_ejercicio[s.ejercicio_id].append(s)

    ejercicios_listos_subir: set[int] = set()
    for ej_id, lista_series in series_por_ejercicio.items():
        meta = prescripciones.get(ej_id)
        if meta and lista_series:
            cumple_reps = all(s.repeticiones_reales >= meta.reps_max for s in lista_series)
            cumple_rir = all((s.rir_real or meta.rir_objetivo) >= meta.rir_objetivo for s in lista_series)
            if cumple_reps and cumple_rir:
                ejercicios_listos_subir.add(ej_id)

    nueva_sesion = SesionEntrenamiento(
        usuario_id=current_user.id,
        rutina_id=rutina.id,
        dia_numero=datos.dia_numero,
        fecha=datos.fecha,
        duracion_minutos=datos.duracion_minutos,
        completada=datos.completada,
    )
    db.add(nueva_sesion)
    db.flush()

    for s in datos.series:
        subir = s.es_efectiva and (s.ejercicio_id in ejercicios_listos_subir)
        registro = RegistroSerie(
            sesion_id=nueva_sesion.id,
            ejercicio_id=s.ejercicio_id,
            numero_serie=s.numero_serie,
            es_efectiva=s.es_efectiva,
            peso_kg=s.peso_kg,
            repeticiones_reales=s.repeticiones_reales,
            rir_real=s.rir_real,
            subir_peso_proxima=subir,
        )
        db.add(registro)

    db.commit()
    db.refresh(nueva_sesion)

    respuesta = SesionOut.model_validate(nueva_sesion)
    respuesta.ejercicios_para_subir_peso = list(ejercicios_listos_subir)
    return respuesta


@router.post("/progreso/evaluaciones", response_model=EvaluacionOut, status_code=status.HTTP_201_CREATED)
def registrar_evaluacion_corporal(
    datos: EvaluacionCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("progreso.ver")),
):
    nueva_eval = EvaluacionCorporal(
        usuario_id=current_user.id,
        **datos.model_dump(),
    )
    db.add(nueva_eval)
    db.commit()
    db.refresh(nueva_eval)
    return nueva_eval


@router.get("/progreso/resumen", response_model=ResumenProgresoOut)
def obtener_resumen_progreso(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("progreso.ver")),
):
    sesiones = (
        db.query(SesionEntrenamiento)
        .filter(
            SesionEntrenamiento.usuario_id == current_user.id,
            SesionEntrenamiento.completada.is_(True),
        )
        .all()
    )

    tonelaje = 0.0
    for sesion in sesiones:
        for serie in sesion.series:
            if serie.es_efectiva:
                tonelaje += float(serie.peso_kg) * serie.repeticiones_reales

    evaluaciones = (
        db.query(EvaluacionCorporal)
        .filter(EvaluacionCorporal.usuario_id == current_user.id)
        .order_by(EvaluacionCorporal.fecha_medicion.asc(), EvaluacionCorporal.id.asc())
        .all()
    )

    peso_inicial = float(evaluaciones[0].peso_kg) if evaluaciones else None
    peso_actual = float(evaluaciones[-1].peso_kg) if evaluaciones else None
    diferencia = round(peso_actual - peso_inicial, 2) if (peso_inicial is not None and peso_actual is not None) else None

    return ResumenProgresoOut(
        total_sesiones_completadas=len(sesiones),
        tonelaje_total_kg=round(tonelaje, 2),
        peso_inicial_kg=peso_inicial,
        peso_actual_kg=peso_actual,
        diferencia_peso_kg=diferencia,
        evaluaciones=evaluaciones,
    )