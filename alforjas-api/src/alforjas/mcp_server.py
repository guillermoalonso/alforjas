"""Servidor MCP: los viajes como herramientas de solo lectura para un asistente (Claude Code u otro).

Es otra puerta de entrada, como `api/`: sin lógica de negocio, llama a los mismos servicios. Vive en el
proceso de la API, en `/mcp`, y solo si hay `MCP_TOKEN` (ver docs/adr/0006). `main.py` importa este
módulo en ese caso y no antes: el SDK ocupa unos 27 MB.

Los docstrings y descripciones de aquí los lee el modelo para decidir qué herramienta usar y cómo.
"""

import hmac
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from alforjas import __version__
from alforjas.core.errors import DomainError
from alforjas.db.session import get_session
from alforjas.embeddings import Embedder
from alforjas.schemas import PoiKind, PoiOut, SearchHit, TripBrief, TripSheet
from alforjas.services import pois, search, trips

_INSTRUCTIONS = """\
Diario personal de viajes en bici: viajes, etapas, paradas y notas de una sola persona.
Para una pregunta abierta («¿dónde dormimos en el Pirineo?») empieza por `buscar` y amplía con `ver_viaje`.
Para fechas, distancias o comparar viajes, usa `listar_viajes`. Distancias en km, desnivel en metros,
horas en UTC y costes en euros. Solo se puede leer. Si algo no aparece, dilo: no lo inventes."""

_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


@asynccontextmanager
async def _reading() -> AsyncIterator[AsyncSession]:
    """Sesión en la que Postgres rechaza cualquier escritura, y errores que el modelo puede leer."""
    async with asynccontextmanager(get_session)() as session:
        await session.execute(text("SET TRANSACTION READ ONLY"))
        try:
            yield session
        except DomainError as exc:
            raise ToolError(exc.message) from exc


def create_mcp(embedder: Callable[[], Embedder]) -> MCPServer:
    mcp = MCPServer(
        "alforjas",
        title="Alforjas",
        version=__version__,
        instructions=_INSTRUCTIONS,
        log_level="WARNING",  # las peticiones ya las registra RequestLogMiddleware
    )

    @mcp.tool(title="Buscar en los viajes", annotations=_READ_ONLY)
    async def buscar(
        consulta: Annotated[str, Field(min_length=1, max_length=200, description="Qué buscas, en español")],
        limite: Annotated[int, Field(ge=1, le=30)] = 10,
    ) -> list[SearchHit]:
        """Busca por significado y por palabras en diarios, fichas y paradas. Los mejores van primero.

        Devuelve fragmentos: para leer el diario completo, usa `ver_viaje` con su `trip_id`.
        """
        async with _reading() as session:
            return await search.search(session, embedder(), consulta, limite)

    @mcp.tool(title="Listar viajes", annotations=_READ_ONLY)
    async def listar_viajes(
        desde: Annotated[date | None, Field(description="Que empiecen este día o después")] = None,
        hasta: Annotated[date | None, Field(description="Que empiecen este día o antes")] = None,
    ) -> list[TripBrief]:
        """Lista los viajes, del más reciente al más antiguo, con fechas, distancia y desnivel.

        Con `desde` o `hasta` no salen los viajes sin fecha.
        """
        async with _reading() as session:
            return await trips.list_briefs(session, desde, hasta)

    @mcp.tool(title="Ver un viaje", annotations=_READ_ONLY)
    async def ver_viaje(trip_id: int) -> TripSheet:
        """Un viaje entero: diario, frase, equipaje, etapas, paradas y pies de foto. Sin el trazado.

        `metrics` trae tiempos, velocidad, altitud, pulso, temperatura…; nulo es que el GPX no lo tenía.
        """
        async with _reading() as session:
            return await trips.get_sheet(session, trip_id)

    @mcp.tool(title="Listar paradas", annotations=_READ_ONLY)
    async def listar_paradas(tipo: PoiKind | None = None) -> list[PoiOut]:
        """Paradas de todos los viajes (dónde se durmió, comió, reparó…), con coste y valoración.

        Para las de un solo viaje, usa `ver_viaje`.
        """
        async with _reading() as session:
            return await pois.list_all(session, tipo)

    return mcp


def http_endpoint(mcp: MCPServer, token: str) -> ASGIApp:
    """El servidor como aplicación ASGI. Hay que tener abierto `mcp.session_manager.run()`."""
    mcp.streamable_http_app(
        # Sin sesiones ni streaming: cada petición se basta sola y no queda nada en memoria.
        stateless_http=True,
        json_response=True,
        # La comprobación de Host protege servidores locales sin contraseña; aquí manda el token.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return _RequireToken(mcp.session_manager.handle_request, token)


class _RequireToken:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self._app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        given = Headers(scope=scope).get("authorization", "").encode()
        if hmac.compare_digest(given, self._expected):
            await self._app(scope, receive, send)
            return
        response = JSONResponse(
            {"detail": "Falta el token de MCP o no es correcto. Revisa la cabecera Authorization."},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)
