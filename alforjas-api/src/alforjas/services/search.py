"""Búsqueda híbrida sobre diarios y paradas: por significado (vectores) y por palabras (texto completo).

Los servicios de viajes y paradas llaman a `index_*` antes de su `commit`, así los datos y su índice
cambian en la misma transacción. Si el modelo falla, se guarda igual (sin vector) y la búsqueda
sigue funcionando por palabras; `alforjas reindex` completa lo que falte.
"""

import asyncio
from collections.abc import Sequence

from sqlalchemy import delete, func, literal_column, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.selectable import Select

from alforjas.core import telemetry
from alforjas.core.errors import BadInput
from alforjas.core.logging import log
from alforjas.db.models import Poi, SearchChunk, Trip
from alforjas.domain.chunking import split_text
from alforjas.embeddings import Embedder
from alforjas.schemas import SearchHit

_CANDIDATES = 30  # cuántos aporta cada método antes de fusionar
_MIN_SIMILARITY = 0.25  # por debajo, con este modelo, casi todo es ruido (ver evals/)
_RRF_K = 60

# Con qué palabras se indexa cada tipo de parada. En alojamiento, comida y taller, decir para qué sirven
# acerca mucho las preguntas al resultado. «otro» no aporta nada y añadirlo empeora la búsqueda.
_KIND_TEXT = {
    "alojamiento": "Alojamiento para dormir",
    "camping": "Camping para dormir",
    "comida": "Sitio para comer",
    "taller": "Taller de reparación de bicicletas",
    "agua": "Agua",
    "actividad": "Actividad",
    "transporte": "Transporte",
}


async def _embed(embedder: Embedder, texts: list[str]) -> list[list[float]] | None:
    try:
        with telemetry.observe_embedding(len(texts)):
            return await asyncio.to_thread(embedder.embed, texts)
    except Exception as exc:  # cualquier fallo del modelo: se degrada a búsqueda por palabras
        log.warning("embeddings_no_disponibles", error=str(exc))
        return None


async def _replace(
    session: AsyncSession,
    embedder: Embedder,
    trip_id: int,
    poi_id: int | None,
    heading: str,
    contents: Sequence[str],
    keywords: str = "",
) -> None:
    same_source = SearchChunk.poi_id.is_(None) if poi_id is None else SearchChunk.poi_id == poi_id
    await session.execute(delete(SearchChunk).where(SearchChunk.trip_id == trip_id, same_source))
    vectors = await _embed(embedder, [". ".join(filter(None, [heading, keywords, c])) for c in contents])
    session.add_all(
        SearchChunk(
            trip_id=trip_id,
            poi_id=poi_id,
            heading=heading,
            content=content,
            keywords=keywords,
            embedding=vectors[i] if vectors else None,
        )
        for i, content in enumerate(contents)
    )


async def index_trip(session: AsyncSession, embedder: Embedder, trip: Trip) -> None:
    """Ficha (región, etiquetas, bici y etapas), diario, frase y equipaje. Necesita `trip.stages` cargado."""
    places = dict.fromkeys(s.name for s in trip.stages)  # sin repetidos y en orden
    card = " · ".join(filter(None, [trip.region, trip.tags, trip.bike, *places]))
    packing = f"Equipaje: {', '.join(trip.packing)}" if trip.packing else ""
    contents = [c for part in (card, trip.description, trip.quote, packing) for c in split_text(part or "")]
    await _replace(session, embedder, trip.id, None, trip.title, contents or [""])


async def index_poi(session: AsyncSession, embedder: Embedder, poi: Poi) -> None:
    contents = split_text(poi.description or "") or [""]
    keywords = _KIND_TEXT.get(poi.kind, "")
    await _replace(session, embedder, poi.trip_id, poi.id, poi.name, contents, keywords)


async def reindex_all(session: AsyncSession, embedder: Embedder) -> int:
    """Rehace el índice entero. Para datos anteriores a la búsqueda o tras cambiar de modelo."""
    trip_ids = (await session.scalars(select(Trip.id).order_by(Trip.id))).all()
    for trip_id in trip_ids:
        trip = await session.get_one(Trip, trip_id, options=[selectinload(Trip.stages)])
        await index_trip(session, embedder, trip)
        for poi in await session.scalars(select(Poi).where(Poi.trip_id == trip_id)):
            await index_poi(session, embedder, poi)
        await session.commit()
    return len(trip_ids)


async def search(session: AsyncSession, embedder: Embedder, query: str, limit: int) -> list[SearchHit]:
    query = query.strip()
    if not query:
        raise BadInput("Escribe qué quieres buscar.")

    words = func.websearch_to_tsquery(literal_column("'spanish'"), query)
    relevance = func.ts_rank_cd(SearchChunk.tsv, words)
    rankings: list[Select[tuple[int, float]]] = [
        _ranking(
            select(SearchChunk.id, (-relevance).label("cost"))
            .where(SearchChunk.tsv.op("@@")(words))
            .order_by(relevance.desc())
        )
    ]
    if vectors := await _embed(embedder, [query]):
        distance = SearchChunk.embedding.cosine_distance(vectors[0])
        rankings.append(
            _ranking(
                select(SearchChunk.id, distance.label("cost"))
                .where(distance <= 1 - _MIN_SIMILARITY)
                .order_by(distance)  # ORDER BY distancia + LIMIT: lo que usa el índice HNSW
            )
        )

    # Fusión por posiciones (RRF): no hay que comparar puntuaciones de escalas distintas.
    scores = union_all(*rankings).subquery()
    fused = select(scores.c.id, func.sum(scores.c.score).label("score")).group_by(scores.c.id).subquery()
    rows = await session.execute(
        select(SearchChunk, Trip.title, Poi.kind, fused.c.score)
        .join(fused, fused.c.id == SearchChunk.id)
        .join(Trip, Trip.id == SearchChunk.trip_id)
        .outerjoin(Poi, Poi.id == SearchChunk.poi_id)
        .order_by(fused.c.score.desc(), SearchChunk.id)
    )

    hits: dict[tuple[int, int | None], SearchHit] = {}
    for chunk, trip_title, kind, score in rows:
        # Un viaje o parada sale una sola vez, con su mejor fragmento.
        hits.setdefault(
            (chunk.trip_id, chunk.poi_id),
            SearchHit(
                trip_id=chunk.trip_id,
                trip_title=trip_title,
                poi_id=chunk.poi_id,
                source="diario" if chunk.poi_id is None else "parada",
                kind=kind,
                title=chunk.heading,
                snippet=chunk.content,
                score=round(float(score), 4),
            ),
        )
    return list(hits.values())[:limit]


def _ranking(candidates: Select[tuple[int, float]]) -> Select[tuple[int, float]]:
    """Convierte «los N mejores» en puntos según su posición: 1/(k + puesto)."""
    top = candidates.limit(_CANDIDATES).subquery()
    position = func.row_number().over(order_by=top.c.cost)
    return select(top.c.id, (1.0 / (_RRF_K + position)).label("score"))
