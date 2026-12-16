"""Búsqueda híbrida contra Postgres real (pgvector + texto completo)."""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from alforjas.api.deps import get_embedder
from alforjas.db.session import get_engine
from alforjas.main import app
from alforjas.services.search import reindex_all
from tests.api.test_api import create_trip
from tests.fakes import BrokenEmbedder, FakeEmbedder


@pytest.fixture
def broken_model() -> Iterator[None]:
    app.dependency_overrides[get_embedder] = BrokenEmbedder
    yield
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()


async def add_stop(
    c: httpx.AsyncClient, trip_id: int, name: str, description: str, kind: str = "otro"
) -> int:
    body = {"name": name, "description": description, "kind": kind, "lat": 42.0, "lon": -1.0}
    r = await c.post(f"/api/trips/{trip_id}/pois", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def find(c: httpx.AsyncClient, q: str) -> list[dict[str, Any]]:
    r = await c.get("/api/search", params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()


async def test_finds_by_words_with_spanish_stemming(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    await add_stop(auth, trip["id"], "Panadería Ramos", "Vendían empanadas enormes.")
    [hit] = await find(auth, "empanada")
    assert (hit["source"], hit["title"], hit["trip_title"]) == ("parada", "Panadería Ramos", "Pirineo")
    assert (hit["kind"], hit["snippet"]) == ("otro", "Vendían empanadas enormes.")


async def test_finds_by_meaning_without_shared_words(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    stop = await add_stop(auth, trip["id"], "La Era", "Albergue limpio junto al río.")
    await add_stop(auth, trip["id"], "Ciclos Ruiz", "Me arreglaron el cambio trasero.")
    hits = await find(auth, "dónde pasar la noche")
    assert [h["poi_id"] for h in hits] == [stop]


async def test_diary_is_indexed_and_follows_edits(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    url = f"/api/trips/{trip['id']}"
    await auth.patch(url, json={"description": "Nos cayó un chaparrón en Roncesvalles."})
    [hit] = await find(auth, "chaparrón")
    assert hit["source"] == "diario" and "Roncesvalles" in hit["snippet"]

    await auth.patch(url, json={"description": "Sol todo el día."})
    assert await find(auth, "chaparrón") == []
    assert len(await find(auth, "sol")) == 1


async def test_stage_names_are_searchable(auth: httpx.AsyncClient) -> None:
    await create_trip(auth)
    [hit] = await find(auth, "Día uno")
    assert hit["source"] == "diario"


async def test_deleted_things_disappear(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    stop = await add_stop(auth, trip["id"], "Fonda", "Cocido memorable.")
    assert await find(auth, "cocido")
    await auth.delete(f"/api/pois/{stop}")
    assert await find(auth, "cocido") == []
    await auth.delete(f"/api/trips/{trip['id']}")
    assert await find(auth, "Pirineo") == []


async def test_without_model_saving_works_and_reindex_completes_it(
    auth: httpx.AsyncClient, broken_model: None
) -> None:
    trip = await create_trip(auth)
    await add_stop(auth, trip["id"], "La Era", "Albergue limpio junto al río.")
    assert await find(auth, "albergue")  # por palabras sigue funcionando
    assert await find(auth, "dónde pasar la noche") == []

    async with get_engine().connect() as conn:
        assert await conn.scalar(text("SELECT count(embedding) FROM search_chunk")) == 0

    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        assert await reindex_all(session, FakeEmbedder()) == 1
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    assert len(await find(auth, "dónde pasar la noche")) == 1


async def test_nothing_to_find_and_bad_queries(auth: httpx.AsyncClient) -> None:
    await create_trip(auth)
    assert await find(auth, "criptomonedas") == []
    assert await find(auth, '"comillas sin cerrar & | ! (') == []
    for q in ("", "   "):
        assert (await auth.get("/api/search", params={"q": q})).status_code in (400, 422)


async def test_stop_type_is_searchable_even_without_description(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    stop = await add_stop(auth, trip["id"], "Casa Paca", "", kind="comida")
    [hit] = await find(auth, "comer")
    # Se encuentra por para qué sirve, pero ese texto añadido no se enseña.
    assert (hit["poi_id"], hit["kind"], hit["snippet"]) == (stop, "comida", "")
