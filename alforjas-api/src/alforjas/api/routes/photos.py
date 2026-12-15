from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse

from alforjas.api.deps import Owner, SessionDep, SettingsDep, StorageDep, read_uploads
from alforjas.schemas import Ok, PhotoOut, PhotoUpdate, UploadResult
from alforjas.services import photos
from alforjas.services.photos import Variant

router = APIRouter(prefix="/api", tags=["fotos"], dependencies=[Owner])


@router.get("/photos")
async def list_placed(session: SessionDep) -> list[PhotoOut]:
    return await photos.list_placed(session)


@router.post("/trips/{trip_id}/photos")
async def upload(
    trip_id: int,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    files: list[UploadFile] = File(...),
    tz: str = Form("", description="Zona horaria de la cámara si la foto no la indica, p. ej. Europe/Lisbon"),
) -> list[UploadResult]:
    data = await read_uploads(files, max_mb=settings.max_upload_mb, max_files=10)
    return await photos.upload(session, storage, trip_id, data, tz or None, settings)


@router.patch("/photos/{photo_id}")
async def update(photo_id: int, body: PhotoUpdate, session: SessionDep) -> PhotoOut:
    return await photos.update(session, photo_id, body)


@router.delete("/photos/{photo_id}")
async def delete(photo_id: int, session: SessionDep, storage: StorageDep) -> Ok:
    await photos.delete(session, storage, photo_id)
    return Ok()


@router.get("/photos/{photo_id}/file/{variant}")
async def file(photo_id: int, variant: Variant, session: SessionDep, storage: StorageDep) -> FileResponse:
    path, name = await photos.file_for(session, storage, photo_id, variant)
    headers = {"Cache-Control": "private, max-age=31536000, immutable"}
    if variant == "original":
        return FileResponse(path, filename=name, headers=headers)
    return FileResponse(path, media_type="image/jpeg", headers=headers)
