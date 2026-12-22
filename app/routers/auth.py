from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from app.models.auth import Rol, Usuario
from app.schemas.auth import TelefonoUpdate, Token, UsuarioCreate, UsuarioOut

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def _serializar_usuario(user: Usuario, rol_nombre: str | None = None) -> UsuarioOut:
    return UsuarioOut(
        id=user.id,
        nombres=user.nombres,
        apellidos=user.apellidos,
        email=user.email,
        telefono=user.telefono,
        activo=user.activo,
        rol_nombre=rol_nombre or user.rol.nombre,
    )


@router.post("/register", response_model=UsuarioOut, status_code=status.HTTP_201_CREATED)
def register_user(user_in: UsuarioCreate, db: Session = Depends(get_db)):
    email_norm = user_in.email.strip().lower()
    if db.query(Usuario).filter(func.lower(Usuario.email) == email_norm).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico ya está registrado",
        )

    rol_cliente = db.query(Rol).filter(Rol.nombre == "cliente").first()
    if not rol_cliente:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Rol 'cliente' no encontrado. Ejecuta scripts/seed.py primero.",
        )

    nuevo_usuario = Usuario(
        rol_id=rol_cliente.id,
        nombres=user_in.nombres,
        apellidos=user_in.apellidos,
        email=email_norm,
        telefono=user_in.telefono,
        password_hash=get_password_hash(user_in.password),
    )
    db.add(nuevo_usuario)
    db.commit()
    db.refresh(nuevo_usuario)

    return _serializar_usuario(nuevo_usuario, rol_nombre=rol_cliente.nombre)


@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email_norm = form_data.username.strip().lower()
    user = db.query(Usuario).filter(func.lower(Usuario.email) == email_norm).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
        )
    if not user.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario inactivo",
        )

    access_token = create_access_token(subject=user.id)
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UsuarioOut)
def read_current_user(current_user: Usuario = Depends(get_current_user)):
    return _serializar_usuario(current_user)


@router.patch("/me/telefono", response_model=UsuarioOut)
def update_current_user_phone(
    payload: TelefonoUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    current_user.telefono = payload.telefono
    db.commit()
    db.refresh(current_user)
    return _serializar_usuario(current_user)