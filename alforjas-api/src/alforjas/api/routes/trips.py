from fastapi import APIRouter, File, Form, UploadFile

from alforjas.api.deps import (
    EmbedderDep,
    Owner,
    SessionDep,
    SettingsDep,
    StorageDep,
    read_uploads,
)
from alforjas.schemas import ImportSummary, Ok, TripDetail, TripListItem, TripSummary, TripUpdate
from alforjas.services import trips

router = APIRouter(prefix="/api/trips", tags=["viajes"], dependencies=[Owner])


@router.get("")
async def list_trips(session: SessionDep) -> list[TripListItem]:
    return await trips.list_trips(session)


@router.post("/import", response_model=TripSummary | ImportSummary)
async def import_trip(
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    files: list[UploadFile] = File(..., description="Uno o varios GPX del mismo viaje (p. ej. uno por día)"),
    title: str = Form(""),
    dry_run: bool = Form(False),
) -> TripSummary | ImportSummary:
    data = await read_uploads(files, max_mb=50, max_files=30)
    if dry_run:
        return await trips.preview(data, settings)
    return await trips.import_trip(session, data, title, settings, embedder)


@router.get("/{trip_id}")
async def get_trip(trip_id: int, session: SessionDep) -> TripDetail:
    return await trips.get_trip(session, trip_id)


@router.post("/{trip_id}/gpx")
async def complete_trip(
    trip_id: int,
    session: SessionDep,
    files: list[UploadFile] = File(..., description="Los mismos GPX con los que se creó el viaje"),
) -> TripDetail:
    return await trips.complete_trip(session, trip_id, await read_uploads(files, max_mb=50, max_files=30))


@router.patch("/{trip_id}")
async def update_trip(
    trip_id: int, body: TripUpdate, session: SessionDep, embedder: EmbedderDep
) -> TripSummary:
    return await trips.update_trip(session, trip_id, body, embedder)


@router.delete("/{trip_id}")
async def delete_trip(trip_id: int, session: SessionDep, storage: StorageDep) -> Ok:
    await trips.delete_trip(session, storage, trip_id)
    return Ok()
