"""Llamada a Overpass (OpenStreetMap). Lo que se pide y cómo se lee está en domain/osm.py.

Los servidores públicos de Overpass son gratuitos y a menudo están saturados o caídos: se prueban en
orden y se pasa al siguiente si uno no puede. Solo una consulta demasiado grande corta la búsqueda,
porque en otro servidor fallaría igual.
"""

from typing import Any, Protocol

import httpx

from alforjas import __version__
from alforjas.core.errors import BadInput, Unavailable
from alforjas.core.logging import log
from alforjas.core.telemetry import mark_error, tracer

TIMEOUT_S = 100  # la consulta lleva [timeout:90]: Overpass corta antes que nosotros
TOO_BIG = ("timed out", "out of memory")  # en el «remark» de Overpass: la consulta, no el servidor


class Overpass(Protocol):
    async def run(self, query: str) -> dict[str, Any]: ...


class _ServerDown(Exception):
    pass


class OverpassClient:
    def __init__(self, urls: list[str], transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.urls = urls
        self.transport = transport

    async def run(self, query: str) -> dict[str, Any]:
        # Overpass pide identificarse; sin datos de quien usa la app.
        headers = {"User-Agent": f"alforjas/{__version__} (planificador de etapas)"}
        async with httpx.AsyncClient(timeout=TIMEOUT_S, headers=headers, transport=self.transport) as client:
            for i, url in enumerate(self.urls):
                with tracer.start_as_current_span("overpass") as span:
                    # El orden, no la dirección: la dirección ya está en la configuración.
                    span.set_attribute("server.index", i)
                    try:
                        return await self._ask(client, url, query)
                    except _ServerDown as exc:
                        mark_error(span, "server_down")
                        log.warning("overpass_server_down", server=i, reason=str(exc))
        raise Unavailable("OpenStreetMap está saturado ahora mismo. Prueba de nuevo dentro de unos minutos.")

    async def _ask(self, client: httpx.AsyncClient, url: str, query: str) -> dict[str, Any]:
        try:
            r = await client.post(url, data={"data": query})
        except httpx.HTTPError as exc:
            raise _ServerDown(type(exc).__name__) from exc
        if r.status_code != 200:
            raise _ServerDown(f"HTTP {r.status_code}")
        try:
            body: dict[str, Any] = r.json()
        except ValueError as exc:
            # Un servidor averiado responde 200 con una página HTML de error.
            raise _ServerDown("respuesta que no es JSON") from exc
        remark = str(body.get("remark", ""))
        if "runtime error" in remark:
            if any(t in remark for t in TOO_BIG):
                raise BadInput(
                    "La búsqueda es demasiado grande para OpenStreetMap: baja la distancia o quita tipos."
                )
            raise _ServerDown("runtime error")
        return body
