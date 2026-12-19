"""Métricas, trazas y, sobre todo, que no se cuele en ellas nada personal."""

import json
from collections.abc import Iterator
from unittest.mock import Mock

import httpx
import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import REGISTRY
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from alforjas.core import telemetry
from alforjas.core.config import get_settings
from alforjas.core.logging import _add_trace_id
from alforjas.db.session import get_engine
from alforjas.main import create_app
from tests.api.test_api import create_trip
from tests.api.test_search import broken_model  # noqa: F401

TOKEN = "token-de-metricas-0123456789-0123456789"
_exporter = InMemorySpanExporter()


@pytest.fixture
def spans() -> Iterator[InMemorySpanExporter]:
    # El proveedor es único por proceso: se instala la primera vez y se vacía en cada test.
    telemetry.setup_tracing("http://127.0.0.1:1/v1/traces", SimpleSpanProcessor(_exporter))
    _exporter.clear()
    yield _exporter
    _exporter.clear()


def count(route: str, status: str, method: str = "GET") -> float:
    labels = {"method": method, "route": route, "status": status}
    return REGISTRY.get_sample_value("alforjas_http_request_duration_seconds_count", labels) or 0


async def test_requests_are_counted_by_route_template(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    ok, missing = count("/api/trips/{trip_id}", "200"), count("/api/trips/{trip_id}", "404")
    await auth.get(f"/api/trips/{trip['id']}")
    await auth.get("/api/trips/999")
    assert count("/api/trips/{trip_id}", "200") == ok + 1
    assert count("/api/trips/{trip_id}", "404") == missing + 1


async def test_bots_do_not_create_series(client: httpx.AsyncClient) -> None:
    before = count("(desconocida)", "404"), count("(desconocida)", "404", "OTRO")
    for path in ("/wp-login.php", "/.env"):
        await client.get(path)
    await client.request("INVENTADO", "/x")
    assert count("(desconocida)", "404") == before[0] + 2
    assert count("(desconocida)", "404", "OTRO") == before[1] + 1


async def test_metrics_need_their_token(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert (await client.get("/metrics")).status_code == 404  # apagado por defecto
    monkeypatch.setenv("METRICS_TOKEN", TOKEN)
    get_settings.cache_clear()
    try:
        app = create_app()
    finally:
        monkeypatch.delenv("METRICS_TOKEN")
        get_settings.cache_clear()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        assert (await c.get("/metrics")).status_code == 401
        r = await c.get("/metrics", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200 and "alforjas_db_query_duration_seconds_bucket" in r.text


async def test_a_request_is_one_trace_down_to_the_database(
    auth: httpx.AsyncClient, spans: InMemorySpanExporter
) -> None:
    await create_trip(auth)
    spans.clear()
    await auth.get("/api/search", params={"q": "albergue"})
    found = {s.name: s for s in spans.get_finished_spans()}
    root = found["GET /api/search"]
    assert root.attributes and root.attributes["http.response.status_code"] == 200
    for child in (found["embeddings"], found["postgres SELECT"]):
        assert child.parent and child.parent.span_id == root.context.span_id


async def test_health_checks_are_not_traced(client: httpx.AsyncClient, spans: InMemorySpanExporter) -> None:
    await client.get("/api/health")
    assert spans.get_finished_spans() == ()


async def test_nothing_personal_reaches_traces(auth: httpx.AsyncClient, spans: InMemorySpanExporter) -> None:
    trip = await create_trip(auth)
    await auth.patch(f"/api/trips/{trip['id']}", json={"description": "secretísimo", "quote": "secretísimo"})
    await auth.get("/api/search", params={"q": "secretísimo"})
    await auth.post("/api/auth/login", json={"password": "secretísimo"})
    finished = spans.get_finished_spans()
    assert len(finished) > 5
    assert "secret" not in "".join(_dump(s) for s in finished)


async def test_failed_query_says_its_type_but_not_its_message(spans: InMemorySpanExporter) -> None:
    with pytest.raises(DBAPIError):
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT CAST(:x AS text)::integer"), {"x": "secretísimo"})
    [span] = [s for s in spans.get_finished_spans() if s.name.startswith("postgres")]
    assert span.attributes and span.attributes["error.type"] and not span.status.is_ok
    assert "secret" not in _dump(span)


async def test_model_failure_is_counted(auth: httpx.AsyncClient, broken_model: None) -> None:  # noqa: F811
    def failures() -> float:
        return REGISTRY.get_sample_value("alforjas_embedding_failures_total") or 0

    before = failures()
    assert (await auth.get("/api/search", params={"q": "albergue"})).status_code == 200
    assert failures() == before + 1


def test_logs_carry_the_trace_id(spans: InMemorySpanExporter) -> None:
    assert "trace_id" not in _add_trace_id(None, "", {})
    with telemetry.tracer.start_as_current_span("x") as span:
        expected = f"{span.get_span_context().trace_id:032x}"
        assert _add_trace_id(None, "", {})["trace_id"] == expected


async def test_unexpected_errors_are_measured_and_logged(
    auth: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, spans: InMemorySpanExporter
) -> None:
    async def boom(_: object) -> None:
        raise ZeroDivisionError

    monkeypatch.setattr("alforjas.services.trips.list_trips", boom)
    log = Mock()
    monkeypatch.setattr("alforjas.core.logging.log", log)
    before = count("/api/trips", "500")
    with pytest.raises(ZeroDivisionError):
        await auth.get("/api/trips")
    assert count("/api/trips", "500") == before + 1
    log.exception.assert_called_once()
    [root] = [s for s in spans.get_finished_spans() if s.name == "GET /api/trips"]
    assert root.attributes and root.attributes["error.type"] == "ZeroDivisionError"


def _dump(span: ReadableSpan) -> str:
    return json.dumps(json.loads(span.to_json()), ensure_ascii=False)
