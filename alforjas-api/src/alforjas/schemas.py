"""Modelos de entrada y salida de la API. Reflejan `CONTRATO_API.md` del frontend.

Separar estos modelos de los de la BD permite cambiar el esquema sin romper el contrato.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, field_serializer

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
class Stop(Out):
    start: datetime
    minutes: int
    km: float


class Climb(Out):
    start_km: float
    length_km: float
    gain_m: int
    grade_pct: float


class Metrics(Out):
    """Nulo = el GPX no lo trae. El significado de cada campo, en domain/metrics.py."""

    distance_km: float
    elapsed_s: int | None
    moving_s: int | None
    avg_kmh: float | None
    max_kmh: float | None
    descent_m: int | None
    ele_min: int | None
    ele_max: int | None
    hr_avg: int | None
    hr_max: int | None
    temp_avg: float | None
    temp_min: float | None
    temp_max: float | None
    cadence_avg: int | None
    cadence_max: int | None
    power_avg: int | None
    power_max: int | None
    climb: Climb | None
    stops: list[Stop]


class TripSummary(Out):
    id: int
    title: str
    description: str
    quote: str
    packing: list[str]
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
    activity: str
    garmin_url: str | None
    metrics: Metrics | None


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
    metrics: Metrics | None  # del viaje entero; nulo si falta el de alguna etapa
    profile: list[list[float | None]]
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
    metrics: Metrics | None


class TripSheet(TripBrief):
    description: str
    quote: str
    packing: list[str]
    metrics: Metrics | None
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
    quote: str | None = Field(None, max_length=500)
    packing: (
        list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]] | None
    ) = Field(None, max_length=200)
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


# ── Planificador ─────────────────────────────────────────────────────────
# Mismos nombres que domain/osm.KINDS. «otro» solo para los waypoints puestos a mano.
PlanKind = Literal[
    "agua",
    "camping",
    "supermercado",
    "restaurante",
    "albergue",
    "tren",
    "bus",
    "carga",
    "refugio",
    "taller",
    "bano",
    "otro",
]
SearchKind = Literal[
    "agua",
    "camping",
    "supermercado",
    "restaurante",
    "albergue",
    "tren",
    "bus",
    "carga",
    "refugio",
    "taller",
    "bano",
]


class PlanWaypoint(BaseModel):
    id: str  # «osm:node/123» o «m:<aleatorio>»
    kind: PlanKind
    name: str
    lat: float
    lon: float
    km: float  # dónde queda en la ruta
    distance_m: int  # a qué distancia de la ruta
    source: Literal["osm", "manual"]


class PlanStage(BaseModel):
    n: int
    start_km: float
    end_km: float
    distance_km: float
    gain_m: int
    loss_m: int
    date: date | None  # con fecha de inicio: el día de esta etapa
    start: list[float]  # [lat, lon]
    end: list[float]


class PlanListItem(BaseModel):
    id: int
    name: str
    distance_km: float
    elevation_gain_m: float
    stage_count: int
    start_date: date | None
    updated_at: datetime


class PlanDetail(PlanListItem):
    source_filename: str
    line: list[list[float]]  # [[lat, lon, km], ...] en orden de marcha
    profile: list[list[float]]  # [[km, altitud], ...]; vacío si la ruta no trae altitud
    cuts: list[float]
    stages: list[PlanStage]
    adults: int
    rooms: int
    waypoints: list[PlanWaypoint]  # ordenados por km
    waypoint_kinds: list[SearchKind]
    max_distance_m: int


class PlanUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    cuts: list[Annotated[float, Field(ge=0)]] | None = Field(None, max_length=200)
    start_date: date | None = None  # null borra la fecha (solo si se envía)
    adults: int | None = Field(None, ge=1, le=30)
    rooms: int | None = Field(None, ge=1, le=30)


class AutoStagesIn(BaseModel):
    """Uno de los dos: km por día o número de días."""

    km_per_day: float | None = Field(None, ge=5, le=500)
    days: int | None = Field(None, ge=1, le=60)


class WaypointSearchIn(BaseModel):
    kinds: list[SearchKind] = Field(min_length=1, max_length=11)
    max_distance_m: int = Field(500, ge=50, le=5000)


class WaypointIn(BaseModel):
    kind: PlanKind = "otro"
    name: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
