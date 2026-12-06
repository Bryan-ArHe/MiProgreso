from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "MiProgreso Backend"
    API_V1_STR: str = "/api/v1"

    # Seguridad / Autenticación (se sobrescriben desde .env)
    SECRET_KEY: str = "cambia_esta_clave_en_tu_archivo_env"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 días

    # Base de Datos (se sobrescribe con la URI del Session Pooler de Supabase en .env)
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/miprogreso_db"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+psycopg://", 1)
            if v.startswith("postgresql://"):
                return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()