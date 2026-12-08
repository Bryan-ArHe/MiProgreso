from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_permission
from app.models.anamnesis import AnamnesisUsuario
from app.models.auth import Usuario
from app.models.entrenamiento import Rutina, RutinaEjercicio
from app.schemas.rutina import EjercicioResumenOut, RutinaEjercicioOut, RutinaOut
from app.services.routine_generator import (
    generar_rutina_personalizada,
    obtener_alternativas_ejercicio,
)

router = APIRouter(prefix="/rutinas", tags=["Rutinas"])


def _serializar_rutina_con_alternativas(
    db: Session,
    rutina: Rutina,
    zonas_lesion: list[str] | None = None,
) -> RutinaOut:
    detalles_ordenados = sorted(
        rutina.ejercicios,
        key=lambda d: (d.dia_numero, d.orden),
    )

    ejercicios_out: list[RutinaEjercicioOut] = []
    for detalle in detalles_ordenados:
        alternativas_db = obtener_alternativas_ejercicio(
            db=db,
            ejercicio_base=detalle.ejercicio,
            zonas_lesion=zonas_lesion,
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
    anamnesis = db.query(AnamnesisUsuario).filter_by(usuario_id=current_user.id).first()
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

    anamnesis = db.query(AnamnesisUsuario).filter_by(usuario_id=current_user.id).first()
    zonas_lesion = anamnesis.zonas_lesion if anamnesis else []

    return _serializar_rutina_con_alternativas(
        db=db,
        rutina=rutina,
        zonas_lesion=zonas_lesion,
    )