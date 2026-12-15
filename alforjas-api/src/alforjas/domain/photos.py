"""Metadatos EXIF (GPS y fecha) y versiones derivadas de las fotos. Sin BD ni red."""

import io
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import PurePath
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from alforjas.core.errors import BadInput

register_heif_opener()  # fotos HEIC de iPhone
Image.MAX_IMAGE_PIXELS = 250_000_000

GPS_IFD = 0x8825
EXIF_IFD = 0x8769
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff"}
WEB_SIZE = 2048
THUMB_SIZE = 480


@dataclass
class ProcessedPhoto:
    original_ext: str
    lat: float | None
    lon: float | None
    taken_at: datetime | None
    width: int
    height: int
    web_jpeg: bytes
    thumb_jpeg: bytes


def _deg(v: Any) -> float:
    d, m, s = (float(x) for x in v)
    return d + m / 60 + s / 3600


def _ref(v: Any) -> str:
    if isinstance(v, bytes):
        v = v.decode(errors="ignore")
    return str(v or "").strip().upper()[:1]


def _offset(s: str) -> timezone | None:
    m = re.match(r"^\s*([+-])(\d{2}):?(\d{2})", s or "")
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))


def extract_meta(img: Image.Image, tz_name: str) -> tuple[float | None, float | None, datetime | None]:
    """(lat, lon, fecha en UTC) según el EXIF.

    Prioridad de la hora: DateTimeOriginal con su zona → hora GPS (siempre UTC) → DateTimeOriginal
    interpretada en `tz_name` (cámaras que no guardan zona horaria).
    """
    exif = img.getexif()
    gps = exif.get_ifd(GPS_IFD)
    lat = lon = None
    try:
        if 2 in gps and 4 in gps:
            lat, lon = _deg(gps[2]), _deg(gps[4])
            if _ref(gps.get(1, "N")) == "S":
                lat = -lat
            if _ref(gps.get(3, "E")) == "W":
                lon = -lon
            if (lat == 0 and lon == 0) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                lat = lon = None
    except (TypeError, ValueError, ZeroDivisionError):
        lat = lon = None

    sub = exif.get_ifd(EXIF_IFD)
    raw = sub.get(36867) or sub.get(36868) or exif.get(306)
    naive = None
    if isinstance(raw, str):
        try:
            naive = datetime.strptime(raw.strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            naive = None
    off = _offset(str(sub.get(36881) or sub.get(36880) or ""))
    if naive and off:
        return lat, lon, naive.replace(tzinfo=off).astimezone(UTC)
    try:
        if 29 in gps and 7 in gps:
            d = datetime.strptime(str(gps[29]).strip("\x00 "), "%Y:%m:%d")
            h, mi, s = (float(x) for x in gps[7])
            return lat, lon, d.replace(tzinfo=UTC) + timedelta(hours=h, minutes=mi, seconds=s)
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    if naive:
        return lat, lon, naive.replace(tzinfo=ZoneInfo(tz_name)).astimezone(UTC)
    return lat, lon, None


def _jpeg(img: Image.Image, size: int, quality: int) -> bytes:
    out = img.copy()
    out.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    # Sin `exif=`: las versiones derivadas no llevan GPS ni modelo de cámara.
    out.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue()


def process_photo(raw: bytes, filename: str, tz_name: str) -> ProcessedPhoto:
    ext = PurePath(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise BadInput(f"{filename}: formato no admitido. Usa JPEG, PNG, WebP o HEIC.")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise BadInput(f"{filename}: no es una imagen válida.") from exc

    lat, lon, taken = extract_meta(img, tz_name)
    rgb = ImageOps.exif_transpose(img).convert("RGB")
    return ProcessedPhoto(
        original_ext=ext,
        lat=lat,
        lon=lon,
        taken_at=taken,
        width=rgb.width,
        height=rgb.height,
        web_jpeg=_jpeg(rgb, WEB_SIZE, 85),
        thumb_jpeg=_jpeg(rgb, THUMB_SIZE, 80),
    )
