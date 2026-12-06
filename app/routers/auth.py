from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from app.models.auth import Rol, Usuario
from app.schemas.auth import Token, UsuarioCreate, UsuarioOut

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/register", response_model=UsuarioOut, status_code=status.HTTP_201_CREATED)
def register_user(user_in: UsuarioCreate, db: Session = Depends(get_db)):
    if db.query(Usuario).filter(Usuario.email == user_in.email).first():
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
        email=user_in.email,
        password_hash=get_password_hash(user_in.password),
    )
    db.add(nuevo_usuario)
    db.commit()
    db.refresh(nuevo_usuario)

    return UsuarioOut(
        id=nuevo_usuario.id,
        nombres=nuevo_usuario.nombres,
        apellidos=nuevo_usuario.apellidos,
        email=nuevo_usuario.email,
        activo=nuevo_usuario.activo,
        rol_nombre=rol_cliente.nombre,
    )


@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.query(Usuario).filter(Usuario.email == form_data.username).first()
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
    return UsuarioOut(
        id=current_user.id,
        nombres=current_user.nombres,
        apellidos=current_user.apellidos,
        email=current_user.email,
        activo=current_user.activo,
        rol_nombre=current_user.rol.nombre,
    )