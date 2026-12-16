from fastapi import APIRouter

from alforjas.api.deps import EmbedderDep, Owner, SessionDep
from alforjas.schemas import Ok, PoiIn, PoiOut, PoiUpdate
from alforjas.services import pois

router = APIRouter(prefix="/api", tags=["paradas"], dependencies=[Owner])


@router.get("/pois")
async def list_all(session: SessionDep) -> list[PoiOut]:
    return await pois.list_all(session)


@router.post("/trips/{trip_id}/pois")
async def create(trip_id: int, body: PoiIn, session: SessionDep, embedder: EmbedderDep) -> PoiOut:
    return await pois.create(session, trip_id, body, embedder)


@router.patch("/pois/{poi_id}")
async def update(poi_id: int, body: PoiUpdate, session: SessionDep, embedder: EmbedderDep) -> PoiOut:
    return await pois.update(session, poi_id, body, embedder)


@router.delete("/pois/{poi_id}")
async def delete(poi_id: int, session: SessionDep) -> Ok:
    await pois.delete(session, poi_id)
    return Ok()
