"""Métricas (Prometheus) y trazas (OpenTelemetry). Ver docs/adr/0007.

Regla de privacidad: aquí no entra nada que escriba la persona. Ni la dirección completa (lleva lo que se
busca), ni parámetros de SQL, ni mensajes de error de la BD. Solo rutas con su plantilla, tiempos y tipos.

Las métricas se cuentan siempre (cuesta microsegundos) y solo se publican si hay `METRICS_TOKEN`. Las
trazas no hacen nada hasta `setup_tracing`: sin él, el SDK ni se importa.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from opentelemetry import trace
from prometheus_client import Counter, Histogram
from sqlalchemy import event
from sqlalchemy.engine import Engine, ExceptionContext

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import SpanProcessor

tracer = trace.get_tracer("alforjas")

HTTP_SECONDS = Histogram(
    "alforjas_http_request_duration_seconds",
    "Duración de las peticiones HTTP",
    ["method", "route", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
DB_SECONDS = Histogram(
    "alforjas_db_query_duration_seconds",
    "Duración de las consultas a Postgres",
    ["operation"],
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 5),
)
EMBEDDING_SECONDS = Histogram(
    "alforjas_embedding_duration_seconds",
    "Duración del modelo de embeddings, por llamada",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
EMBEDDING_FAILURES = Counter(
    "alforjas_embedding_failures_total", "Veces que falló el modelo y se siguió solo por palabras"
)
LOGIN_FAILURES = Counter("alforjas_login_failures_total", "Contraseñas incorrectas")

_METHODS = {"GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"}
_OPERATIONS = {"SELECT", "INSERT", "UPDATE", "DELETE", "WITH"}


def route_of(scope: Any) -> str:
    """Plantilla de la ruta (`/api/trips/{trip_id}`).

    Con la dirección real habría una serie por viaje, y otra por cada cosa que pruebe un bot.
    """
    return getattr(scope.get("route"), "path", None) or "(desconocida)"


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_SECONDS.labels(method if method in _METHODS else "OTRO", route, str(status)).observe(seconds)


@contextmanager
def observe_embedding(texts: int) -> Iterator[None]:
    start = time.perf_counter()
    with tracer.start_as_current_span(
        "embeddings",
        attributes={"alforjas.texts": texts},
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield
        except Exception as exc:
            EMBEDDING_FAILURES.inc()
            mark_error(span, type(exc).__name__)
            raise
        EMBEDDING_SECONDS.observe(time.perf_counter() - start)


def mark_error(span: trace.Span, kind: str) -> None:
    span.set_attribute("error.type", kind)
    span.set_status(trace.StatusCode.ERROR)


def current_trace_id() -> str | None:
    context = trace.get_current_span().get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else None


def setup_tracing(endpoint: str, processor: "SpanProcessor | None" = None) -> None:
    """Envía las trazas por OTLP/HTTP, en segundo plano: si el destino no responde, la API sigue igual."""
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    if isinstance(trace.get_tracer_provider(), TracerProvider):
        return  # ya está; OpenTelemetry solo admite uno por proceso
    provider = TracerProvider(resource=Resource.create({"service.name": "alforjas-api"}))
    provider.add_span_processor(processor or BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)


# ── Consultas a la BD ────────────────────────────────────────────────────
# Eventos de SQLAlchemy sobre la clase `Engine`: valen para cualquier motor que se cree.


@event.listens_for(Engine, "before_cursor_execute")
def _query_starts(conn: Any, *_: Any) -> None:
    conn.info["alforjas_started"] = (time.time_ns(), time.perf_counter())


@event.listens_for(Engine, "after_cursor_execute")
def _query_ends(conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
    _record_query(conn, statement, None)


@event.listens_for(Engine, "handle_error")
def _query_fails(context: ExceptionContext) -> None:
    if context.connection is not None and context.statement:
        _record_query(context.connection, context.statement, type(context.original_exception).__name__)


def _record_query(conn: Any, statement: str, error: str | None) -> None:
    started = conn.info.pop("alforjas_started", None)
    if started is None:
        return
    word = statement.split(None, 1)[0].upper() if statement.strip() else ""
    operation = word if word in _OPERATIONS else "OTRA"
    DB_SECONDS.labels(operation).observe(time.perf_counter() - started[1])
    span = tracer.start_span(
        f"postgres {operation}",
        kind=trace.SpanKind.CLIENT,
        start_time=started[0],
        # El texto lleva marcadores ($1), no valores.
        attributes={"db.system.name": "postgresql", "db.query.text": statement[:2000]},
    )
    if error:
        mark_error(span, error)
    span.end()
