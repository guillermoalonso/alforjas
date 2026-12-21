"""Configuración de tests.

Los tests de API usan un Postgres de verdad (el mismo motor que producción): `TEST_DATABASE_URL`.
En CI lo levanta GitHub Actions como servicio; en local, `make db` o tu propio Postgres.
"""

import os
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator

import pytest

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://alforjas:alforjas@localhost:5432/alforjas_test"
)
PASSWORD = "una-contraseña-de-prueba"

# El entorno se fija ANTES de importar la app: Settings lee las variables al crearse.
os.environ.update(
    DATABASE_URL=TEST_DB,
    DATA_DIR=tempfile.mkdtemp(prefix="alforjas-test-"),
    SECRET_KEY="clave-secreta-de-tests-0123456789",
    COOKIE_SECURE="false",
    LOG_JSON="false",
    LOG_LEVEL="WARNING",
    CORS_ORIGINS="https://rutas.example.com",
)
from alforjas.core.security import hash_password  # noqa: E402

os.environ["ADMIN_PASSWORD_HASH"] = hash_password(PASSWORD, iterations=1_000)

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alforjas.api.deps import get_embedder, get_limiter  # noqa: E402
from alforjas.db.session import get_engine  # noqa: E402
from alforjas.main import app  # noqa: E402
from tests.fakes import FakeEmbedder  # noqa: E402

app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()


@pytest.fixture(scope="session", autouse=True)
def _migrate(request: pytest.FixtureRequest) -> None:
    """Aplica las migraciones una vez: así los tests también prueban que Alembic funciona."""
    if not any("api" in str(item.fspath) for item in request.session.items):
        return
    env = {**os.environ, "DATABASE_URL": TEST_DB}
    for cmd in (["downgrade", "base"], ["upgrade", "head"]):
        subprocess.run([sys.executable, "-m", "alembic", *cmd], check=True, env=env, capture_output=True)  # noqa: S603


@pytest.fixture(autouse=True)
async def _clean_db(request: pytest.FixtureRequest) -> None:
    if "api" not in str(request.node.fspath):
        return
    async with get_engine().begin() as conn:
        await conn.execute(
            text("TRUNCATE trip, stage, stage_track, photo, poi, search_chunk, plan RESTART IDENTITY CASCADE")
        )
    get_limiter().reset("127.0.0.1")


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def auth(client: httpx.AsyncClient) -> httpx.AsyncClient:
    r = await client.post("/api/auth/login", json={"password": PASSWORD})
    assert r.status_code == 200, r.text
    return client
