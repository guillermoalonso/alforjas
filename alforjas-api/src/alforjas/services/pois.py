"""Paradas (puntos de interés) de un viaje."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from alforjas.core.errors import NotFound
from alforjas.db.models import Poi, Trip
from alforjas.schemas import PoiIn, PoiOut, PoiUpdate


def poi_out(p: Poi) -> PoiOut:
    return PoiOut(
        id=p.id,
        trip_id=p.trip_id,
        kind=p.kind,
        name=p.name,
        description=p.description,
        lat=p.lat,
        lon=p.lon,
        day=p.day,
        cost=float(p.cost) if p.cost is not None else None,
        url=p.url,
        rating=p.rating,
    )


def _values(data: dict[str, object]) -> dict[str, object]:
    if data.get("url") is not None:
        data["url"] = str(data["url"])
    if data.get("cost") is not None:
        data["cost"] = Decimal(str(data["cost"]))
    return data


async def list_all(session: AsyncSession) -> list[PoiOut]:
    return [poi_out(p) for p in await session.scalars(select(Poi).order_by(Poi.trip_id, Poi.day, Poi.id))]


async def create(session: AsyncSession, trip_id: int, data: PoiIn) -> PoiOut:
    if await session.get(Trip, trip_id) is None:
        raise NotFound("Ese viaje no existe o se ha borrado.")
    poi = Poi(trip_id=trip_id, **_values(data.model_dump()))
    session.add(poi)
    await session.commit()
    return poi_out(poi)


async def _get(session: AsyncSession, poi_id: int) -> Poi:
    p = await session.get(Poi, poi_id)
    if p is None:
        raise NotFound("Esa parada no existe o se ha borrado.")
    return p


async def update(session: AsyncSession, poi_id: int, data: PoiUpdate) -> PoiOut:
    p = await _get(session, poi_id)
    for k, v in _values(data.model_dump(exclude_unset=True)).items():
        if v is None and k in ("kind", "name", "lat", "lon"):
            continue  # obligatorios: null significa «no cambiar»
        if v is None and k in ("description", "url"):
            v = ""
        setattr(p, k, v)
    await session.commit()
    return poi_out(p)


async def delete(session: AsyncSession, poi_id: int) -> None:
    await session.delete(await _get(session, poi_id))
    await session.commit()
