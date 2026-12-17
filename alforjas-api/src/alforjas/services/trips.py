"""Casos de uso de viajes. No saben nada de HTTP: reciben datos y una sesión, devuelven esquemas."""

import asyncio
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from alforjas.core.config import Settings, get_settings
from alforjas.core.errors import NotEligible, NotFound
from alforjas.db.models import Photo, Poi, Stage, StageTrack, Trip
from alforjas.domain import gpx
from alforjas.embeddings import Embedder
from alforjas.schemas import (
    ImportSummary,
    StageBrief,
    StageOut,
    StagePreview,
    TripBrief,
    TripDetail,
    TripListItem,
    TripSheet,
    TripSummary,
    TripUpdate,
)
from alforjas.storage import Storage

from . import photos as photo_service
from . import search as search_service
from .pois import poi_out


def _summary(a: gpx.TripAnalysis) -> ImportSummary:
    return ImportSummary(
        distance_km=a.distance_km,
        elevation_gain_m=a.elevation_gain_m,
        days=a.days,
        has_times=a.has_times,
        start_time=a.start,
        end_time=a.end,
        eligible=a.eligible,
        reasons=a.reasons,
        rule=a.rule,
        stages=[
            StagePreview(
                name=t.name,
                filename=t.filename,
                distance_km=round(t.distance_km, 2),
                elevation_gain_m=round(t.elevation_gain_m),
                points=len(t.points),
            )
            for t in a.tracks
        ],
    )


def _analyze_files(files: Sequence[tuple[str, bytes]], settings: Settings) -> gpx.TripAnalysis:
    tracks = [gpx.parse_gpx(data, name) for name, data in files]
    return gpx.analyze(tracks, settings.default_tz, settings.min_km, settings.min_days)


async def preview(files: Sequence[tuple[str, bytes]], settings: Settings) -> ImportSummary:
    # Leer GPX grandes es CPU pura: a un hilo, para no bloquear el bucle de eventos.
    return _summary(await asyncio.to_thread(_analyze_files, files, settings))


async def import_trip(
    session: AsyncSession,
    files: Sequence[tuple[str, bytes]],
    title: str,
    settings: Settings,
    embedder: Embedder,
) -> TripSummary:
    a = await asyncio.to_thread(_analyze_files, files, settings)
    if not a.eligible:
        raise NotEligible(
            f"Se queda corto: {a.distance_km:.0f} km en {a.days} día(s). {a.rule}. "
            "Las salidas cortas no se guardan."
        )

    simplified = await asyncio.to_thread(
        lambda: [(gpx.simplify(t.segments, 5), gpx.simplify(t.segments, 60)) for t in a.tracks]
    )
    trip = Trip(
        title=(title.strip() or a.tracks[0].name or "Viaje sin nombre")[:200],
        distance_km=a.distance_km,
        elevation_gain_m=a.elevation_gain_m,
        days=a.days,
        start_time=a.start,
        end_time=a.end,
        profile=a.profile,
        profile_overview=a.profile_overview,
    )
    for i, (t, (detail, overview)) in enumerate(zip(a.tracks, simplified, strict=True)):
        stage = Stage(
            position=i,
            name=t.name[:300],
            source_filename=t.filename[:300],
            distance_km=round(t.distance_km, 2),
            elevation_gain_m=round(t.elevation_gain_m),
            start_time=gpx.to_dt(t.start_epoch),
            end_time=gpx.to_dt(t.end_epoch),
            start_km=a.stage_start_km[i],
            geometry_detail=detail,
            geometry_overview=overview,
        )
        trip.stages.append(stage)
    session.add(trip)
    await session.flush()  # ya tenemos ids de etapa
    for stage, t in zip(trip.stages, a.tracks, strict=True):
        session.add(StageTrack(stage_id=stage.id, points=[[list(p) for p in seg] for seg in t.segments]))
    await search_service.index_trip(session, embedder, trip)
    await session.commit()
    return TripSummary.model_validate(trip)


async def _get(session: AsyncSession, trip_id: int) -> Trip:
    trip = await session.get(Trip, trip_id, options=[selectinload(Trip.stages)])
    if trip is None:
        raise NotFound("Ese viaje no existe o se ha borrado.")
    return trip


async def list_trips(session: AsyncSession) -> list[TripListItem]:
    trips = (
        await session.scalars(
            select(Trip)
            .options(selectinload(Trip.stages))
            .order_by(Trip.start_time.desc().nulls_last(), Trip.id.desc())
        )
    ).all()
    counts = dict((await session.execute(select(Photo.trip_id, func.count()).group_by(Photo.trip_id))).all())
    return [
        TripListItem(
            **TripSummary.model_validate(t).model_dump(),
            geometry=[seg for s in t.stages for seg in s.geometry_overview],
            profile=t.profile_overview,
            photo_count=counts.get(t.id, 0),
        )
        for t in trips
    ]


async def get_trip(session: AsyncSession, trip_id: int) -> TripDetail:
    trip = await _get(session, trip_id)
    photos = (
        await session.scalars(
            select(Photo).where(Photo.trip_id == trip_id).order_by(Photo.taken_at.nulls_last(), Photo.id)
        )
    ).all()
    pois = (await session.scalars(select(Poi).where(Poi.trip_id == trip_id).order_by(Poi.day, Poi.id))).all()
    return TripDetail(
        **TripSummary.model_validate(trip).model_dump(),
        stages=[
            StageOut(
                id=s.id,
                name=s.name,
                filename=s.source_filename,
                distance_km=s.distance_km,
                elevation_gain_m=s.elevation_gain_m,
                start_time=s.start_time,
                end_time=s.end_time,
                start_km=s.start_km,
                geometry=s.geometry_detail,
            )
            for s in trip.stages
        ],
        profile=trip.profile,
        photos=[photo_service.photo_out(p) for p in photos],
        pois=[poi_out(p) for p in pois],
    )


async def list_briefs(
    session: AsyncSession, since: date | None = None, until: date | None = None
) -> list[TripBrief]:
    """Solo las columnas que hacen falta: ni trazados ni perfiles salen de la BD."""
    query = select(*(getattr(Trip, f) for f in TripBrief.model_fields))
    # Los días son los de aquí, no los de UTC: una salida a las 00:30 es de ese día.
    tz = ZoneInfo(get_settings().default_tz)
    if since:
        query = query.where(Trip.start_time >= datetime.combine(since, time.min, tz))
    if until:
        query = query.where(Trip.start_time < datetime.combine(until + timedelta(days=1), time.min, tz))
    rows = await session.execute(query.order_by(Trip.start_time.desc().nulls_last(), Trip.id.desc()))
    return [TripBrief.model_validate(r) for r in rows]


async def get_sheet(session: AsyncSession, trip_id: int) -> TripSheet:
    trip = await get_trip(session, trip_id)
    return TripSheet(
        **trip.model_dump(include=set(TripBrief.model_fields)),
        description=trip.description,
        stages=[StageBrief.model_validate(s) for s in trip.stages],
        pois=trip.pois,
        photo_count=len(trip.photos),
        photo_captions=[p.caption for p in trip.photos if p.caption],
    )


async def update_trip(
    session: AsyncSession, trip_id: int, data: TripUpdate, embedder: Embedder
) -> TripSummary:
    trip = await _get(session, trip_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is None and k != "rating":
            continue  # null en un campo de texto = no tocarlo
        setattr(trip, k, v)
    if changes.keys() & {"title", "description", "region", "tags", "bike"}:
        await search_service.index_trip(session, embedder, trip)
    await session.commit()
    return TripSummary.model_validate(trip)


async def delete_trip(session: AsyncSession, storage: Storage, trip_id: int) -> None:
    trip = await _get(session, trip_id)
    photos = (await session.scalars(select(Photo).where(Photo.trip_id == trip_id))).all()
    await session.delete(trip)  # etapas, trazas, fotos y paradas caen en cascada (ON DELETE CASCADE)
    await session.commit()
    # Los ficheros se borran después del commit: si el commit falla, no perdemos fotos.
    for p in photos:
        photo_service.delete_files(storage, p)
