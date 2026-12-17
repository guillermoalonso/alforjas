"""Modelos de entrada y salida de la API. Reflejan `CONTRATO_API.md` del frontend.

Separar estos modelos de los de la BD permite cambiar el esquema sin romper el contrato.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_serializer

PoiKind = Literal["alojamiento", "comida", "actividad", "agua", "taller", "camping", "transporte", "otro"]
LocationSource = Literal["exif", "track", "manual"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── Sesión ───────────────────────────────────────────────────────────────
class LoginIn(BaseModel):
    password: str = Field(min_length=1, max_length=500)


class Ok(BaseModel):
    ok: bool = True


# ── Viajes ───────────────────────────────────────────────────────────────
class TripSummary(Out):
    id: int
    title: str
    description: str
    region: str
    bike: str
    tags: str
    rating: int | None
    color: str
    distance_km: float
    elevation_gain_m: float
    days: int
    start_time: datetime | None
    end_time: datetime | None


class TripListItem(TripSummary):
    geometry: list[list[list[float]]]
    profile: list[list[float]]
    photo_count: int


class StageOut(Out):
    id: int
    name: str
    filename: str
    distance_km: float
    elevation_gain_m: float
    start_time: datetime | None
    end_time: datetime | None
    start_km: float
    geometry: list[list[list[float]]]


class PhotoOut(Out):
    id: int
    trip_id: int
    caption: str
    original_name: str
    lat: float | None
    lon: float | None
    location_source: LocationSource | None
    taken_at: datetime | None
    width: int
    height: int
    thumb_url: str
    web_url: str


class PoiOut(Out):
    id: int
    trip_id: int
    kind: PoiKind
    name: str
    description: str
    lat: float
    lon: float
    day: date | None
    cost: float | None
    url: str
    rating: int | None

    @field_serializer("cost")
    def _cost(self, v: float | None) -> float | None:
        return float(v) if v is not None else None


class TripDetail(TripSummary):
    stages: list[StageOut]
    profile: list[list[float]]
    photos: list[PhotoOut]
    pois: list[PoiOut]


# ── Para asistentes (MCP) ────────────────────────────────────────────────
# Sin geometrías, perfiles ni colores: gastarían contexto del modelo sin decirle nada.
class TripBrief(Out):
    id: int
    title: str
    region: str
    bike: str
    tags: str
    rating: int | None
    distance_km: float
    elevation_gain_m: float
    days: int
    start_time: datetime | None
    end_time: datetime | None


class StageBrief(Out):
    name: str
    distance_km: float
    elevation_gain_m: float
    start_time: datetime | None
    end_time: datetime | None


class TripSheet(TripBrief):
    description: str
    stages: list[StageBrief]
    pois: list[PoiOut]
    photo_count: int
    photo_captions: list[str]


class StagePreview(BaseModel):
    name: str
    filename: str
    distance_km: float
    elevation_gain_m: float
    points: int


class ImportSummary(BaseModel):
    distance_km: float
    elevation_gain_m: float
    days: int
    has_times: bool
    start_time: datetime | None
    end_time: datetime | None
    eligible: bool
    reasons: list[str]
    rule: str
    stages: list[StagePreview]


class TripUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=50_000)
    region: str | None = Field(None, max_length=200)
    bike: str | None = Field(None, max_length=200)
    tags: str | None = Field(None, max_length=500)
    rating: int | None = Field(None, ge=1, le=5)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


# ── Búsqueda ─────────────────────────────────────────────────────────────
class SearchHit(BaseModel):
    trip_id: int
    trip_title: str
    poi_id: int | None
    source: Literal["diario", "parada"]
    kind: PoiKind | None  # tipo de parada; nulo en los resultados del viaje
    title: str
    snippet: str
    score: float  # solo sirve para ordenar: no es un porcentaje


# ── Fotos ────────────────────────────────────────────────────────────────
class UploadResult(BaseModel):
    file: str
    photo: PhotoOut | None = None
    error: str | None = None


class PhotoUpdate(BaseModel):
    caption: str | None = Field(None, max_length=2000)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)


# ── Paradas ──────────────────────────────────────────────────────────────
class PoiIn(BaseModel):
    kind: PoiKind = "otro"
    name: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=10_000)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    day: date | None = None
    cost: float | None = Field(None, ge=0, le=1_000_000)
    url: HttpUrl | Literal[""] = ""
    rating: int | None = Field(None, ge=1, le=5)


class PoiUpdate(BaseModel):
    kind: PoiKind | None = None
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=10_000)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    day: date | None = None
    cost: float | None = Field(None, ge=0, le=1_000_000)
    url: HttpUrl | Literal[""] | None = None
    rating: int | None = Field(None, ge=1, le=5)
