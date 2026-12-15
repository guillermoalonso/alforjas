"""Fotos: subir, ubicar por GPS o por la hora, editar, borrar y servir."""

import asyncio
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from alforjas.core.config import Settings
from alforjas.core.errors import BadInput, DomainError, NotFound
from alforjas.db.models import Photo, Stage, StageTrack, Trip
from alforjas.domain.gpx import locate_at
from alforjas.domain.photos import process_photo
from alforjas.schemas import PhotoOut, PhotoUpdate, UploadResult
from alforjas.storage import Storage

Variant = Literal["thumb", "web", "original"]


def _key(p: Photo, variant: Variant) -> str:
    ext = p.original_ext if variant == "original" else ".jpg"
    return f"photos/{variant}/{p.storage_key[:2]}/{p.storage_key}{ext}"


def photo_out(p: Photo) -> PhotoOut:
    return PhotoOut(
        id=p.id,
        trip_id=p.trip_id,
        caption=p.caption,
        original_name=p.original_name,
        lat=p.lat,
        lon=p.lon,
        location_source=p.location_source,
        taken_at=p.taken_at,
        width=p.width,
        height=p.height,
        thumb_url=f"/api/photos/{p.id}/file/thumb",
        web_url=f"/api/photos/{p.id}/file/web",
    )


def delete_files(storage: Storage, p: Photo) -> None:
    for v in ("thumb", "web", "original"):
        storage.delete(_key(p, v))


async def _timed_points(session: AsyncSession, trip_id: int) -> list[tuple[float, float, float]]:
    rows = (
        await session.scalars(select(StageTrack.points).join(Stage).where(Stage.trip_id == trip_id))
    ).all()
    pts = [(p[3], p[0], p[1]) for segs in rows for seg in segs for p in seg if p[3] is not None]
    pts.sort()
    return pts


async def upload(
    session: AsyncSession,
    storage: Storage,
    trip_id: int,
    files: Sequence[tuple[str, bytes]],
    tz: str | None,
    settings: Settings,
) -> list[UploadResult]:
    if await session.get(Trip, trip_id) is None:
        raise NotFound("Ese viaje no existe o se ha borrado.")
    tz_name = tz or settings.default_tz
    timed: list[tuple[float, float, float]] | None = None
    results: list[UploadResult] = []

    for name, raw in files:
        try:
            meta = await asyncio.to_thread(process_photo, raw, name, tz_name)
        except DomainError as exc:
            results.append(UploadResult(file=name, error=exc.message))
            continue

        lat, lon = meta.lat, meta.lon
        source = "exif" if lat is not None else None
        if lat is None and meta.taken_at is not None:
            if timed is None:
                timed = await _timed_points(session, trip_id)
            pos = locate_at(timed, meta.taken_at.timestamp())
            if pos:
                lat, lon = pos
                source = "track"

        photo = Photo(
            trip_id=trip_id,
            storage_key=uuid.uuid4().hex,
            original_name=name[:255],
            original_ext=meta.original_ext,
            has_original=settings.keep_photo_originals,
            lat=lat,
            lon=lon,
            location_source=source,
            taken_at=meta.taken_at,
            width=meta.width,
            height=meta.height,
        )
        storage.save(_key(photo, "web"), meta.web_jpeg)
        storage.save(_key(photo, "thumb"), meta.thumb_jpeg)
        if settings.keep_photo_originals:
            storage.save(_key(photo, "original"), raw)
        session.add(photo)
        try:
            await session.commit()
        except Exception:
            delete_files(storage, photo)  # no dejar ficheros huérfanos
            raise
        results.append(UploadResult(file=name, photo=photo_out(photo)))
    return results


async def list_placed(session: AsyncSession) -> list[PhotoOut]:
    rows = await session.scalars(select(Photo).where(Photo.lat.is_not(None)).order_by(Photo.taken_at))
    return [photo_out(p) for p in rows]


async def _get(session: AsyncSession, photo_id: int) -> Photo:
    p = await session.get(Photo, photo_id)
    if p is None:
        raise NotFound("Esa foto no existe o se ha borrado.")
    return p


async def update(session: AsyncSession, photo_id: int, data: PhotoUpdate) -> PhotoOut:
    p = await _get(session, photo_id)
    fields = data.model_dump(exclude_unset=True)
    if "caption" in fields:
        p.caption = fields["caption"] or ""
    if "lat" in fields or "lon" in fields:
        lat, lon = fields.get("lat"), fields.get("lon")
        if (lat is None) != (lon is None):
            raise BadInput("Envía latitud y longitud juntas, o las dos a null para quitar la ubicación.")
        p.lat, p.lon = lat, lon
        p.location_source = "manual" if lat is not None else None
    await session.commit()
    return photo_out(p)


async def delete(session: AsyncSession, storage: Storage, photo_id: int) -> None:
    p = await _get(session, photo_id)
    await session.delete(p)
    await session.commit()
    delete_files(storage, p)


async def file_for(
    session: AsyncSession, storage: Storage, photo_id: int, variant: Variant
) -> tuple[Path, str]:
    p = await _get(session, photo_id)
    if variant == "original" and not p.has_original:
        raise NotFound("Esta foto no guarda el original; solo la versión web.")
    path = storage.path(_key(p, variant))
    if not path.exists():
        raise NotFound("El fichero de esta foto no está en el almacenamiento.")
    return path, p.original_name or path.name
