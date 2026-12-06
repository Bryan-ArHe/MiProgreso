from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_permission
from app.models.anamnesis import AnamnesisUsuario, EvaluacionCorporal
from app.models.auth import Usuario
from app.schemas.anamnesis import AnamnesisCreate, AnamnesisOut

router = APIRouter(prefix="/anamnesis", tags=["Anamnesis"])


@router.post("/", response_model=AnamnesisOut)
def guardar_anamnesis(
    datos: AnamnesisCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("anamnesis.gestionar")),
):
    if not datos.parq_apto:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El cuestionario PAR-Q indica que se requiere autorización médica antes de iniciar entrenamiento de fuerza.",
        )

    anamnesis = db.query(AnamnesisUsuario).filter_by(usuario_id=current_user.id).first()

    if anamnesis:
        for campo, valor in datos.model_dump().items():
            setattr(anamnesis, campo, valor)
    else:
        anamnesis = AnamnesisUsuario(
            usuario_id=current_user.id,
            **datos.model_dump(),
        )
        db.add(anamnesis)

        # Registrar automáticamente el peso inicial como línea base en evaluaciones_corporales
        eval_inicial = EvaluacionCorporal(
            usuario_id=current_user.id,
            peso_kg=datos.peso_inicial_kg,
            notas="Línea base registrada desde anamnesis inicial",
        )
        db.add(eval_inicial)

    db.commit()
    db.refresh(anamnesis)
    return anamnesis


@router.get("/me", response_model=AnamnesisOut)
def obtener_mi_anamnesis(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_permission("anamnesis.gestionar")),
):
    anamnesis = db.query(AnamnesisUsuario).filter_by(usuario_id=current_user.id).first()
    if not anamnesis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario aún no ha completado su anamnesis",
        )
    return anamnesis