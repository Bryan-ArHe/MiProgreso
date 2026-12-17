from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import anamnesis, auth, routines, sesiones, membresia, perfil

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # En producción puedes restringir a tus dominios
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(anamnesis.router, prefix=settings.API_V1_STR)
app.include_router(routines.router, prefix=settings.API_V1_STR)
app.include_router(sesiones.router, prefix=settings.API_V1_STR)
app.include_router(membresia.router, prefix=settings.API_V1_STR)
app.include_router(perfil.router, prefix=settings.API_V1_STR)


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"status": "ok", "service": settings.PROJECT_NAME}