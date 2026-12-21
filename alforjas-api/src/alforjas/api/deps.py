"""Dependencias de FastAPI: lo que cada ruta necesita, inyectado (y fácil de sustituir en tests)."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from alforjas.core.config import Settings, get_settings
from alforjas.core.errors import BadInput
from alforjas.core.security import COOKIE_NAME, LoginRateLimiter, SessionSigner
from alforjas.db.session import get_session
from alforjas.embeddings import Embedder, OnnxEmbedder
from alforjas.services.osm import Overpass, OverpassClient
from alforjas.storage import LocalStorage, Storage

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@lru_cache
def _storage(root: str) -> LocalStorage:
    return LocalStorage(root)


def get_storage(settings: SettingsDep) -> Storage:
    return _storage(settings.data_dir)


StorageDep = Annotated[Storage, Depends(get_storage)]


@lru_cache
def _embedder(model_dir: str) -> OnnxEmbedder:
    return OnnxEmbedder(model_dir)


def get_embedder(settings: SettingsDep) -> Embedder:
    return _embedder(settings.embedding_model_dir)


EmbedderDep = Annotated[Embedder, Depends(get_embedder)]


def get_overpass(settings: SettingsDep) -> Overpass:
    return OverpassClient(settings.overpass_urls)


OverpassDep = Annotated[Overpass, Depends(get_overpass)]


def get_signer(settings: SettingsDep) -> SessionSigner:
    return SessionSigner(settings.secret_key.get_secret_value(), settings.session_hours * 3600)


_limiter = LoginRateLimiter()


def get_limiter() -> LoginRateLimiter:
    return _limiter


def require_owner(request: Request, signer: Annotated[SessionSigner, Depends(get_signer)]) -> None:
    token = request.cookies.get(COOKIE_NAME)
    if not token or not signer.verify(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Inicia sesión para continuar.")


Owner = Depends(require_owner)


def client_ip(request: Request) -> str:
    # Detrás de Caddy/Ingress, la última IP de X-Forwarded-For es la que vio el proxy (no falsificable).
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "desconocida"


async def read_uploads(files: list[UploadFile], max_mb: int, max_files: int) -> list[tuple[str, bytes]]:
    if len(files) > max_files:
        raise BadInput(f"Sube como máximo {max_files} ficheros a la vez.")
    out = []
    limit = max_mb * 1024 * 1024
    for f in files:
        data = await f.read(limit + 1)
        if len(data) > limit:
            raise BadInput(f"{f.filename}: supera {max_mb} MB.")
        out.append((f.filename or "fichero", data))
    return out
