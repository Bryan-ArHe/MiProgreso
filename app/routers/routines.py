from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_permission
from app.models.anamnesis import AnamnesisUsuario
from app.models.auth import Usuario
from app.models.entrenamiento import Rutina, RutinaEjercicio
from app.schemas.rutina import RutinaOut
from app.services.routine_generator import generar_rutina_personalizada

router = APIRouter(prefix="/rutinas", tags=["Rutinas"])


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

    return (
        db.query(Rutina)
        .options(joinedload(Rutina.ejercicios).joinedload(RutinaEjercicio.ejercicio))
        .filter(Rutina.id == rutina.id)
        .first()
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
    return rutina