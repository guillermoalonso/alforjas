"""Configuración: todo sale de variables de entorno (o de `.env` en local). Nunca del código."""

from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Infraestructura ──────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://alforjas:alforjas@localhost:5432/alforjas"
    data_dir: str = "./data"
    # Modelo de embeddings para la búsqueda (`make model` lo descarga aquí).
    embedding_model_dir: str = "./models"

    # ── Seguridad ────────────────────────────────────────────────────
    # `alforjas hash-password` genera este valor.
    admin_password_hash: SecretStr
    # Cadena aleatoria larga: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
    secret_key: SecretStr = Field(min_length=24)
    session_hours: int = 24 * 7
    cookie_secure: bool = True
    # Solo si frontend y API van en subdominios distintos y quieres compartir la cookie (".tudominio.com").
    cookie_domain: str | None = None
    # Token del servidor MCP (`alforjas secret-key` genera uno). Sin él, `/mcp` no existe.
    mcp_token: SecretStr | None = Field(None, min_length=32)
    # Orígenes del frontend con permiso para llamar a la API con cookies. Separados por comas.
    cors_origins: Annotated[list[str], NoDecode] = []

    # ── Reglas del producto ──────────────────────────────────────────
    min_km: float = 40.0
    min_days: int = 2
    default_tz: str = "Europe/Madrid"
    max_upload_mb: int = 60
    keep_photo_originals: bool = True
    # Servidores de Overpass (OpenStreetMap) para los waypoints del planificador, separados por comas.
    # Son públicos y gratuitos; si uno está saturado o caído, se prueba el siguiente.
    overpass_urls: Annotated[list[str], NoDecode] = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]

    # ── Operación ────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_json: bool = True
    debug: bool = False
    # Publica `/metrics` para Prometheus, con este token (`alforjas secret-key` genera uno).
    metrics_token: SecretStr | None = Field(None, min_length=32)
    # Destino OTLP/HTTP de las trazas, p. ej. http://jaeger:4318/v1/traces. Sin él, no hay trazas.
    otlp_traces_endpoint: str | None = None

    @field_validator("mcp_token", "metrics_token", "otlp_traces_endpoint", mode="before")
    @classmethod
    def _empty_is_off(cls, v: object) -> object:
        return v or None  # `MCP_TOKEN=` (y los demás) en el .env significa apagado

    @field_validator("cors_origins", "overpass_urls", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip().rstrip("/") for o in v.split(",") if o.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
