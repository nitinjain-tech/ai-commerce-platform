from functools import lru_cache
from pathlib import Path
from typing import List, Union

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_JWT_SECRET = "development-secret-key-must-be-changed-in-production-min-32-chars"


def _resolve_root_env_file() -> str:
    """
    Resolve the single repo-root `.env` regardless of working directory.
    Safe inside Docker containers (where `docker-compose.yml` is absent): falls back to
    `".env"`, which pydantic-settings silently ignores while reading OS environment variables.
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "docker-compose.yml").is_file():
            return str(parent / ".env")
    return ".env"


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    PROJECT_NAME: str = "DhanDesk"
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    @field_validator("DEBUG", mode="before")
    @classmethod
    def assemble_debug(cls, v: Union[str, bool, int]) -> bool:
        if isinstance(v, str):
            v_lower = v.strip().lower()
            if v_lower in ("release", "prod", "production", "false", "0", "no", "off"):
                return False
            if v_lower in ("debug", "dev", "development", "true", "1", "yes", "on"):
                return True
        return bool(v)

    # CORS & Host Security
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:4200", "http://127.0.0.1:4200"]
    TRUSTED_HOSTS: Union[List[str], str] = ["*"]

    @field_validator("CORS_ORIGINS", "TRUSTED_HOSTS", mode="before")
    @classmethod
    def assemble_csv_list(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    # Databases
    # Used for migrations and DDL (superuser/migration owner)
    MIGRATION_DATABASE_URL: str = Field(
        default="postgresql+asyncpg://commerce_admin:commerce_admin_secret@localhost:5433/commerce_db"
    )
    # Used at runtime (non-superuser with RLS enforcement)
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://commerce_app:commerce_app_secret@localhost:5433/commerce_db"
    )
    TEST_DATABASE_URL: str = Field(
        default="postgresql+asyncpg://commerce_app:commerce_app_secret@localhost:5433/commerce_test_db"
    )

    @field_validator("DATABASE_URL", "MIGRATION_DATABASE_URL", "TEST_DATABASE_URL", mode="before")
    @classmethod
    def normalize_async_db_url(cls, v: str) -> str:
        """Ensure PostgreSQL URLs use the asyncpg driver (e.g. Render/Neon inject postgres://)."""
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+asyncpg://", 1)
            if v.startswith("postgresql://"):
                return v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v

    # JWT & Auth
    JWT_SECRET_KEY: str = _DEV_DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "ai-commerce-platform"
    JWT_AUDIENCE: str = "commerce-api"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Cookie Settings for Refresh Token
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: Union[str, None] = None

    # Security, Rate Limits & Upload Caps
    RATE_LIMIT_ENABLED: bool = True
    EXPOSE_API_DOCS: bool = False
    MAX_IMAGE_UPLOAD_BYTES: int = 5 * 1024 * 1024
    MAX_CSV_UPLOAD_BYTES: int = 2 * 1024 * 1024
    MAX_CSV_ROWS: int = 5000

    # Storage
    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_PATH: str = "./uploads"
    AZURE_STORAGE_CONNECTION_STRING: Union[str, None] = None
    AZURE_STORAGE_CONTAINER: str = "media"

    # AI Platform (defaults to deterministic mock provider in dev/test until configured)
    AI_PROVIDER: str = "mock"
    GEMINI_API_KEY: Union[str, None] = None
    GEMINI_API_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    OPENAI_API_KEY: Union[str, None] = None
    OPENAI_API_BASE_URL: str = "https://api.openai.com/v1"
    AI_DEFAULT_CHAT_MODEL: str = "gemini-3.5-flash-lite"
    AI_DEFAULT_EMBEDDING_MODEL: str = "gemini-embedding-001"
    AI_EMBEDDING_DIMENSIONS: int = 768
    AI_REQUEST_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_RETRIES: int = 2
    AI_DEFAULT_MAX_OUTPUT_TOKENS: int = 1024

    # Observability
    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=_resolve_root_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in ("production", "prod")

    def validate_runtime_security(self) -> None:
        """Fail fast on insecure configuration in production deployments."""
        if not self.is_production:
            return
        if self.JWT_SECRET_KEY == _DEV_DEFAULT_JWT_SECRET or len(self.JWT_SECRET_KEY.strip()) < 32:
            raise RuntimeError(
                "FATAL: JWT_SECRET_KEY must be overridden with >= 32 random characters in production."
            )
        if any(origin.strip() == "*" for origin in self.CORS_ORIGINS):
            raise RuntimeError(
                "FATAL: Wildcard CORS origin '*' is forbidden in production."
            )

        provider = (self.AI_PROVIDER or "mock").strip().lower()
        if provider not in ("mock", "gemini", "openai"):
            raise RuntimeError(
                f"FATAL: Unsupported AI_PROVIDER '{provider}'. Supported: mock, gemini, openai."
            )
        if provider == "gemini" and not (self.GEMINI_API_KEY or "").strip():
            raise RuntimeError(
                "FATAL: GEMINI_API_KEY must be set in production when AI_PROVIDER=gemini."
            )
        if provider == "openai" and not (self.OPENAI_API_KEY or "").strip():
            raise RuntimeError(
                "FATAL: OPENAI_API_KEY must be set in production when AI_PROVIDER=openai."
            )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
