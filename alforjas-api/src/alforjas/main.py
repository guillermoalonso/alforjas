from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app
from starlette.routing import Route

from alforjas import __version__
from alforjas.api.bearer import RequireToken
from alforjas.api.deps import get_embedder
from alforjas.api.routes import auth, health, photos, plans, pois, search, trips
from alforjas.core import telemetry
from alforjas.core.config import get_settings
from alforjas.core.errors import DomainError
from alforjas.core.logging import RequestLogMiddleware, configure_logging, log
from alforjas.db.session import dispose_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    mcp_running: AbstractAsyncContextManager[None] = getattr(app.state, "mcp_running", nullcontext())
    log.info("startup", version=__version__)
    async with mcp_running:
        yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    if settings.otlp_traces_endpoint:
        telemetry.setup_tracing(settings.otlp_traces_endpoint)

    app = FastAPI(
        title="Alforjas API",
        version=__version__,
        lifespan=lifespan,
        # La documentación interactiva solo en desarrollo: en producción no hay por qué enseñar la API.
        docs_url="/api/docs" if settings.debug else None,
        redoc_url=None,
        # FastAPI trae su propia telemetría y guarda la dirección entera, con lo que se busca (`?q=…`), y
        # los mensajes de error. La nuestra (core/telemetry.py) no: solo esa.
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
        openapi_url="/api/openapi.json" if settings.debug else None,
    )

    app.add_middleware(RequestLogMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
            max_age=600,
        )

    @app.exception_handler(DomainError)
    async def _domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(x) for x in first.get("loc", [])[1:]) or "petición"
        return JSONResponse(
            {"detail": f"Revisa el campo «{field}»: {first.get('msg', 'valor no válido')}."},
            status_code=422,
        )

    for r in (
        health.router,
        auth.router,
        trips.router,
        photos.router,
        pois.router,
        search.router,
        plans.router,
    ):
        app.include_router(r)

    if settings.metrics_token:
        metrics = RequireToken(make_asgi_app(), settings.metrics_token.get_secret_value())
        app.router.routes.append(Route("/metrics", metrics, methods=["GET"]))

    if settings.mcp_token:
        # Importado aquí: quien no lo usa no paga su memoria.
        from alforjas.mcp_server import create_mcp, http_endpoint

        mcp = create_mcp(lambda: get_embedder(settings))  # el mismo modelo ya cargado que usa la API
        endpoint = http_endpoint(mcp, settings.mcp_token.get_secret_value())
        # Solo POST: un GET abriría un canal de avisos que aquí nunca envía nada y no se cierra.
        app.router.routes.append(Route("/mcp", endpoint, methods=["POST"]))
        app.state.mcp_running = mcp.session_manager.run()
    return app


app = create_app()
