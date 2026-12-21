"""Esquema de la base de datos. Cualquier cambio aquí necesita una migración de Alembic."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from alforjas.embeddings import EMBEDDING_DIM

from .base import Base, utcnow

POI_KINDS = ("alojamiento", "comida", "actividad", "agua", "taller", "camping", "transporte", "otro")

# Tipos JSONB: geometrías y perfiles se leen enteros y nunca se consultan por dentro,
# así que una columna JSON es más simple que una tabla de puntos o PostGIS.
JsonList = list[Any]


class Trip(Base):
    __tablename__ = "trip"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    region: Mapped[str] = mapped_column(String(200), default="")
    bike: Mapped[str] = mapped_column(String(200), default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    quote: Mapped[str] = mapped_column(String(500), default="")  # la frase que motivó durante el viaje
    packing: Mapped[list[str]] = mapped_column(JSONB, default=list)  # lo que se llevó, en su orden
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    color: Mapped[str] = mapped_column(String(7), default="#2F4858")
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    elevation_gain_m: Mapped[float] = mapped_column(Float, default=0)
    days: Mapped[int] = mapped_column(Integer, default=1)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Perfil interactivo de la ficha, un punto cada ~300 m:
    # [[km, altitud, lat, lon, km/h, pulso, temperatura, cadencia, vatios], ...]
    profile: Mapped[JsonList] = mapped_column(JSONB, default=list)
    # [[km, altitud], ...] ~160 puntos — silueta de la portada
    profile_overview: Mapped[JsonList] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    stages: Mapped[list["Stage"]] = relationship(
        back_populates="trip", order_by="Stage.position", cascade="all, delete-orphan", passive_deletes=True
    )


class Stage(Base):
    """Un GPX dentro de un viaje (normalmente, un día)."""

    __tablename__ = "stage"

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trip.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(300), default="")
    source_filename: Mapped[str] = mapped_column(String(300), default="")
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    elevation_gain_m: Mapped[float] = mapped_column(Float, default=0)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_km: Mapped[float] = mapped_column(Float, default=0)
    geometry_detail: Mapped[JsonList] = mapped_column(JSONB)  # simplificada a ~5 m
    geometry_overview: Mapped[JsonList] = mapped_column(JSONB)  # simplificada a ~60 m
    activity: Mapped[str] = mapped_column(String(50), default="")  # «cycling», «gravel_cycling»…
    # domain/metrics.Metrics. Nulo en etapas anteriores a esta columna: `alforjas recompute` lo rellena.
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))

    trip: Mapped[Trip] = relationship(back_populates="stages")


class StageTrack(Base):
    """Traza completa con horas, en tabla aparte para no cargarla al listar.

    Solo se lee para ubicar fotos por la hora (y, más adelante, para el asistente).
    """

    __tablename__ = "stage_track"

    stage_id: Mapped[int] = mapped_column(ForeignKey("stage.id", ondelete="CASCADE"), primary_key=True)
    # Por segmento, los campos de domain/gpx.Point sin los sensores nulos del final.
    points: Mapped[JsonList] = mapped_column(JSONB)


class Photo(Base):
    __tablename__ = "photo"
    __table_args__ = (
        CheckConstraint(
            "location_source IS NULL OR location_source IN ('exif', 'track', 'manual')",
            name="location_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trip.id", ondelete="CASCADE"), index=True)
    storage_key: Mapped[str] = mapped_column(String(64), unique=True)
    original_name: Mapped[str] = mapped_column(String(255), default="")
    original_ext: Mapped[str] = mapped_column(String(8), default=".jpg")
    has_original: Mapped[bool] = mapped_column(default=True)
    caption: Mapped[str] = mapped_column(String(2000), default="")
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    location_source: Mapped[str | None] = mapped_column(String(10))
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Poi(Base):
    __tablename__ = "poi"
    __table_args__ = (
        CheckConstraint(f"kind IN {POI_KINDS!r}", name="kind"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trip.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="otro")
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    day: Mapped[date | None] = mapped_column(Date)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # dinero: nunca float
    url: Mapped[str] = mapped_column(String(1000), default="")
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SearchChunk(Base):
    """Fragmento indexado para la búsqueda: de la ficha y el diario (`poi_id` nulo) o de una parada.

    Es un derivado de `trip` y `poi`: se puede rehacer entero con `alforjas reindex`.
    """

    __tablename__ = "search_chunk"
    __table_args__ = (
        Index("ix_search_chunk_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_search_chunk_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trip.id", ondelete="CASCADE"), index=True)
    poi_id: Mapped[int | None] = mapped_column(ForeignKey("poi.id", ondelete="CASCADE"), index=True)
    heading: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)  # lo que se enseña como fragmento
    # Palabras que ayudan a encontrarlo pero no se enseñan (para qué sirve cada tipo de parada).
    keywords: Mapped[str] = mapped_column(String(100), default="")
    # Nulo si el modelo no estaba disponible al guardar: ese fragmento solo se encuentra por palabras.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('spanish', heading || ' ' || keywords || ' ' || content)", persisted=True),
    )


class Plan(Base):
    """Una ruta por hacer, partida en etapas (ver domain/plan.py)."""

    __tablename__ = "plan"
    __table_args__ = (
        CheckConstraint("adults BETWEEN 1 AND 30", name="adults_range"),
        CheckConstraint("rooms BETWEEN 1 AND 30", name="rooms_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    source_filename: Mapped[str] = mapped_column(String(300), default="")
    # [[lat, lon, altitud | null], ...] simplificada (domain/plan.simplify_route), en orden de marcha.
    points: Mapped[JsonList] = mapped_column(JSONB)
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    elevation_gain_m: Mapped[float] = mapped_column(Float, default=0)
    cuts: Mapped[list[float]] = mapped_column(JSONB, default=list)  # km donde empieza cada etapa desde la 2.ª
    start_date: Mapped[date | None] = mapped_column(Date)
    adults: Mapped[int] = mapped_column(SmallInteger, default=2)
    rooms: Mapped[int] = mapped_column(SmallInteger, default=1)
    # [{id, kind, name, lat, lon, km, distance_m, source}]: los de OSM y los puestos a mano.
    waypoints: Mapped[JsonList] = mapped_column(JSONB, default=list)
    # La última búsqueda en OSM, para volver a enseñarla igual.
    waypoint_kinds: Mapped[list[str]] = mapped_column(JSONB, default=list)
    max_distance_m: Mapped[int] = mapped_column(Integer, default=500)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
