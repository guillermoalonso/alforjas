from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from alforjas.core.config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _sessionmaker
    if _engine is None:
        _engine = create_async_engine(get_settings().database_url, pool_pre_ping=True, pool_size=5)
        # expire_on_commit=False: tras el commit los objetos siguen usables para construir la respuesta.
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = _sessionmaker = None


async def get_session() -> AsyncIterator[AsyncSession]:
    get_engine()
    if _sessionmaker is None:  # imposible tras get_engine(); lo comprobamos para mypy sin usar assert
        raise RuntimeError("Base de datos no inicializada")
    async with _sessionmaker() as session:
        yield session
