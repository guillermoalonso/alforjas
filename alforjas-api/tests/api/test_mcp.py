"""Servidor MCP por HTTP, con el cliente oficial y contra Postgres real."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from alforjas.core.config import Settings, get_settings
from alforjas.main import create_app, lifespan
from alforjas.mcp_server import _reading
from tests.api.test_api import create_trip
from tests.api.test_search import add_stop
from tests.fakes import FakeEmbedder

TOKEN = "token-de-prueba-0123456789-0123456789"
PING = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@asynccontextmanager
async def mcp_http(monkeypatch: pytest.MonkeyPatch, token: str) -> AsyncIterator[httpx2.AsyncClient]:
    """La app completa con `MCP_TOKEN`. No es un fixture: el SDK exige abrir y cerrar en la misma tarea."""
    monkeypatch.setenv("MCP_TOKEN", TOKEN)
    monkeypatch.setattr("alforjas.main.get_embedder", lambda _: FakeEmbedder())
    get_settings.cache_clear()
    try:
        app = create_app()
    finally:
        monkeypatch.delenv("MCP_TOKEN")
        get_settings.cache_clear()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with (
        lifespan(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="https://api.example.com", headers=headers
        ) as http,
    ):
        yield http


@asynccontextmanager
async def mcp_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Client]:
    async with (
        mcp_http(monkeypatch, TOKEN) as http,
        Client(streamable_http_client("https://api.example.com/mcp", http_client=http)) as client,
    ):
        yield client


async def call(client: Client, tool: str, **args: Any) -> Any:
    result = await client.call_tool(tool, args)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content.get("result", result.structured_content)


async def test_off_without_token(client: httpx.AsyncClient) -> None:
    assert (await client.post("/mcp", json=PING, headers=ACCEPT)).status_code == 404


@pytest.mark.parametrize("token", ["", "otro", TOKEN + "x", "ñ"])
async def test_rejects_missing_or_wrong_token(monkeypatch: pytest.MonkeyPatch, token: str) -> None:
    async with mcp_http(monkeypatch, "") as http:
        auth = {"Authorization": f"Bearer {token}".encode()} if token else {}
        r = await http.post("/mcp", json=PING, headers={**ACCEPT, **auth})  # type: ignore[dict-item]
    assert r.status_code == 401
    assert "token" in r.json()["detail"]


async def test_session_cookie_is_not_enough(auth: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async with mcp_http(monkeypatch, "") as http:
        http.cookies.update(dict(auth.cookies))
        r = await http.post("/mcp", json=PING, headers=ACCEPT)
    assert r.status_code == 401


async def test_get_does_not_leave_a_stream_open(monkeypatch: pytest.MonkeyPatch) -> None:
    async with mcp_http(monkeypatch, TOKEN) as http:
        assert (await http.get("/mcp", headers=ACCEPT)).status_code == 405


def test_short_token_is_refused_and_empty_means_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_TOKEN", "corto")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("MCP_TOKEN", "")
    assert Settings().mcp_token is None


async def test_every_tool_is_read_only_and_described(monkeypatch: pytest.MonkeyPatch) -> None:
    async with mcp_client(monkeypatch) as c:
        tools = (await c.list_tools()).tools
    assert {t.name for t in tools} == {"buscar", "listar_viajes", "ver_viaje", "listar_paradas"}
    assert all(t.description and t.annotations and t.annotations.read_only_hint for t in tools)


async def test_search_then_open_the_trip(auth: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    trip = await create_trip(auth)
    await auth.patch(f"/api/trips/{trip['id']}", json={"description": "Nos cayó un chaparrón."})
    stop = await add_stop(auth, trip["id"], "La Era", "Albergue limpio junto al río.", "alojamiento")
    async with mcp_client(monkeypatch) as c:
        [hit] = await call(c, "buscar", consulta="dónde pasar la noche")
        assert (hit["trip_id"], hit["poi_id"]) == (trip["id"], stop)
        sheet = await call(c, "ver_viaje", trip_id=hit["trip_id"])
    assert sheet["description"] == "Nos cayó un chaparrón."
    assert len(sheet["stages"]) == 2
    assert [p["name"] for p in sheet["pois"]] == ["La Era"]
    assert "geometry" not in json.dumps(sheet) and "profile" not in sheet


async def test_list_trips_by_date(auth: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    trip = await create_trip(auth)
    day = trip["start_time"][:10]
    async with mcp_client(monkeypatch) as c:
        assert [t["title"] for t in await call(c, "listar_viajes")] == ["Pirineo"]
        assert len(await call(c, "listar_viajes", desde=day, hasta=day)) == 1
        assert await call(c, "listar_viajes", hasta="1999-12-31") == []
        assert await call(c, "listar_viajes", desde="2999-01-01") == []


async def test_list_stops_by_kind(auth: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    trip = await create_trip(auth)
    await add_stop(auth, trip["id"], "La Era", "", "alojamiento")
    await add_stop(auth, trip["id"], "Casa Paca", "", "comida")
    async with mcp_client(monkeypatch) as c:
        assert len(await call(c, "listar_paradas")) == 2
        assert [p["name"] for p in await call(c, "listar_paradas", tipo="comida")] == ["Casa Paca"]


async def test_errors_tell_the_model_what_happened(monkeypatch: pytest.MonkeyPatch) -> None:
    async with mcp_client(monkeypatch) as c:
        missing = await c.call_tool("ver_viaje", {"trip_id": 999})
        blank = await c.call_tool("buscar", {"consulta": "   "})
    assert missing.is_error and "no existe" in str(missing.content)
    assert blank.is_error and "Escribe qué quieres buscar" in str(blank.content)


async def test_database_refuses_writes(auth: httpx.AsyncClient) -> None:
    await create_trip(auth)
    with pytest.raises(DBAPIError, match="read-only"):
        async with _reading() as session:
            await session.execute(text("DELETE FROM trip"))
    assert len((await auth.get("/api/trips")).json()) == 1
