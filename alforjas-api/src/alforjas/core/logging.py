"""Logs estructurados (JSON) con un id por petición.

Cada línea de log es un JSON con `request_id`, así se pueden seguir todas las líneas de una
petición en Loki/Grafana (fase de observabilidad). En local, `LOG_JSON=false` los pinta legibles.
"""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from opentelemetry.trace import SpanKind
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from alforjas.core import telemetry

_QUIET = ("/api/health", "/api/health/ready", "/metrics")  # las piden máquinas cada pocos segundos


def _add_trace_id(_: Any, __: str, event: structlog.types.EventDict) -> structlog.types.EventDict:
    if trace_id := telemetry.current_trace_id():
        event["trace_id"] = trace_id
    return event


def configure_logging(level: str = "INFO", json: bool = True) -> None:
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_trace_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level.upper()]),
        cache_logger_on_first_use=True,
    )


log = structlog.get_logger()


class RequestLogMiddleware(BaseHTTPMiddleware):
    """Asigna un request_id, lo devuelve en la cabecera y registra método, ruta, estado y duración.

    Es el único sitio por el que pasan todas las peticiones, así que de aquí salen el log, la métrica y la
    traza, con los mismos números.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        if request.url.path in _QUIET:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        with telemetry.tracer.start_as_current_span(
            request.method, kind=SpanKind.SERVER, record_exception=False, set_status_on_exception=False
        ) as span:
            start = time.perf_counter()
            status = 500
            try:
                response = await call_next(request)
                status = response.status_code
            except Exception as exc:
                telemetry.mark_error(span, type(exc).__name__)
                log.exception("request.failed", method=request.method, path=request.url.path)
                raise
            finally:
                seconds = time.perf_counter() - start
                route = telemetry.route_of(request.scope)
                telemetry.observe_request(request.method, route, status, seconds)
                span.update_name(f"{request.method} {route}")
                span.set_attributes(
                    {
                        "http.request.method": request.method,
                        "http.route": route,
                        "http.response.status_code": status,
                        "alforjas.request_id": request_id,
                    }
                )
            if status >= 500:
                telemetry.mark_error(span, str(status))
            log.info(
                "request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round(seconds * 1000, 1),
            )
        response.headers["X-Request-ID"] = request_id
        return response
