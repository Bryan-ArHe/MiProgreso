from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Gym SaaS Backend"
    API_V1_STR: str = "/api/v1"
    
    # Seguridad / Autenticación
    SECRET_KEY: str = "clave_secreta_por_defecto_cambiar_en_produccion"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 días
    
    # Base de Datos
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/gym_saas_db"

    # Lee automáticamente las variables desde el archivo .env
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

settings = Settings()