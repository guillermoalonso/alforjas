"""Planificador de etapas: guardar una ruta, partirla en etapas, añadirle waypoints y exportarla."""

import asyncio
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from alforjas.core.errors import BadInput, NotFound
from alforjas.db.models import Plan
from alforjas.domain import osm
from alforjas.domain import plan as route
from alforjas.domain.gpx import elevation_gain
from alforjas.schemas import (
    AutoStagesIn,
    PlanDetail,
    PlanListItem,
    PlanStage,
    PlanUpdate,
    PlanWaypoint,
    WaypointIn,
    WaypointSearchIn,
)

from .osm import Overpass

# Tipos de waypoint donde tiene sentido acabar una etapa: el reparto automático los prefiere.
SLEEP_KINDS = {"camping", "albergue", "refugio"}


# ── Lectura ─────────────────────────────────────────────────────────────────
def _km(p: Plan) -> list[float]:
    return route.cumulative_km(p.points)


def _detail(p: Plan) -> PlanDetail:
    km = _km(p)
    stages = route.stages(p.points, km, p.cuts)
    return PlanDetail(
        id=p.id,
        name=p.name,
        source_filename=p.source_filename,
        distance_km=round(p.distance_km, 2),
        elevation_gain_m=round(p.elevation_gain_m),
        stage_count=len(stages),
        start_date=p.start_date,
        updated_at=p.updated_at,
        line=[[pt[0], pt[1], round(k, 3)] for pt, k in zip(p.points, km, strict=True)],
        profile=route.profile(p.points, km),
        cuts=p.cuts,
        stages=[
            PlanStage(
                n=s.n,
                start_km=round(s.start_km, 3),
                end_km=round(s.end_km, 3),
                distance_km=round(s.distance_km, 2),
                gain_m=round(s.gain_m),
                loss_m=round(s.loss_m),
                date=p.start_date + timedelta(days=s.n - 1) if p.start_date else None,
                start=[round(s.start[0], 6), round(s.start[1], 6)],
                end=[round(s.end[0], 6), round(s.end[1], 6)],
            )
            for s in stages
        ],
        adults=p.adults,
        rooms=p.rooms,
        waypoints=[PlanWaypoint(**w) for w in p.waypoints],
        waypoint_kinds=p.waypoint_kinds,
        max_distance_m=p.max_distance_m,
    )


async def _get(session: AsyncSession, plan_id: int) -> Plan:
    p = await session.get(Plan, plan_id)
    if p is None:
        raise NotFound("Esa planificación no existe o se ha borrado.")
    return p


async def list_plans(session: AsyncSession) -> list[PlanListItem]:
    out = []
    for p in await session.scalars(select(Plan).order_by(Plan.updated_at.desc())):
        out.append(
            PlanListItem(
                id=p.id,
                name=p.name,
                distance_km=round(p.distance_km, 2),
                elevation_gain_m=round(p.elevation_gain_m),
                stage_count=len(p.cuts) + 1,
                start_date=p.start_date,
                updated_at=p.updated_at,
            )
        )
    return out


async def get_plan(session: AsyncSession, plan_id: int) -> PlanDetail:
    return await asyncio.to_thread(_detail, await _get(session, plan_id))


async def _save(session: AsyncSession, p: Plan) -> PlanDetail:
    await session.commit()
    await session.refresh(p)
    return await asyncio.to_thread(_detail, p)


# ── Crear, cambiar, borrar ──────────────────────────────────────────────────
def _read(data: bytes, filename: str) -> tuple[str, list[route.RoutePoint], float, float]:
    name, points = route.parse_route(data, filename)
    distance = route.cumulative_km(points)[-1]
    gain = elevation_gain([pt[2] for pt in points])  # con todos los puntos: la cifra más fiel
    return name, route.simplify_route(points), distance, gain


async def create(session: AsyncSession, filename: str, data: bytes, name: str) -> PlanDetail:
    track_name, points, distance, gain = await asyncio.to_thread(_read, data, filename)
    if distance < 1:
        raise BadInput(f"{filename}: la ruta mide menos de 1 km.")
    p = Plan(
        name=(name.strip() or track_name)[:200],
        source_filename=filename[:300],
        points=points,
        distance_km=distance,
        elevation_gain_m=gain,
        cuts=[],
        waypoints=[],
        waypoint_kinds=[],
        max_distance_m=500,
        adults=2,
        rooms=1,
    )
    session.add(p)
    return await _save(session, p)


async def update(session: AsyncSession, plan_id: int, data: PlanUpdate) -> PlanDetail:
    p = await _get(session, plan_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        p.name = changes["name"].strip() or p.name
    if changes.get("cuts") is not None:
        p.cuts = route.normalize_cuts(changes["cuts"], _km(p)[-1])
    if "start_date" in changes:
        p.start_date = changes["start_date"]
    for field in ("adults", "rooms"):
        if changes.get(field) is not None:
            setattr(p, field, changes[field])
    return await _save(session, p)


async def delete(session: AsyncSession, plan_id: int) -> None:
    await session.delete(await _get(session, plan_id))
    await session.commit()


async def reverse(session: AsyncSession, plan_id: int) -> PlanDetail:
    p = await _get(session, plan_id)
    total = _km(p)[-1]
    p.points, p.cuts = route.reverse(p.points, p.cuts, total)
    # Lo que se sube en un sentido se baja en el otro: el desnivel cambia.
    p.elevation_gain_m = elevation_gain([pt[2] for pt in p.points])
    p.waypoints = sorted(({**w, "km": round(total - w["km"], 3)} for w in p.waypoints), key=lambda w: w["km"])
    return await _save(session, p)


async def auto_stages(session: AsyncSession, plan_id: int, data: AutoStagesIn) -> PlanDetail:
    if (data.km_per_day is None) == (data.days is None):
        raise BadInput("Indica los km por día o el número de días, uno de los dos.")
    p = await _get(session, plan_id)
    anchors = [w["km"] for w in p.waypoints if w["kind"] in SLEEP_KINDS]
    p.cuts = route.auto_cuts(_km(p)[-1], km_per_day=data.km_per_day, days=data.days, anchors=anchors)
    return await _save(session, p)


# ── Waypoints ───────────────────────────────────────────────────────────────
def _locate(p: Plan, found: list[osm.Found], max_distance_m: int) -> list[dict[str, Any]]:
    km = _km(p)
    where = route.project_many(p.points, km, [(f.lat, f.lon) for f in found])
    out = {}
    for f, (at, dist) in zip(found, where, strict=True):
        if dist <= max_distance_m:
            out[f.osm_id] = {
                "id": f"osm:{f.osm_id}",
                "kind": f.kind,
                "name": f.name,
                "lat": round(f.lat, 6),
                "lon": round(f.lon, 6),
                "km": round(at, 3),
                "distance_m": round(dist),
                "source": "osm",
            }
    return list(out.values())


async def search_waypoints(
    session: AsyncSession, plan_id: int, data: WaypointSearchIn, overpass: Overpass
) -> PlanDetail:
    """Busca en OSM y sustituye los waypoints de OSM anteriores. Los puestos a mano se quedan."""
    p = await _get(session, plan_id)
    kinds: list[str] = list(dict.fromkeys(data.kinds))
    line = await asyncio.to_thread(osm.query_line, [(pt[0], pt[1]) for pt in p.points], data.max_distance_m)
    body = await overpass.run(osm.build_query(line, kinds, data.max_distance_m))
    found = osm.parse_response(body, kinds)
    located = await asyncio.to_thread(_locate, p, found, data.max_distance_m)
    if len(located) > osm.MAX_RESULTS:
        raise BadInput(
            f"Salen {len(located)} waypoints, demasiados para un GPX manejable. "
            "Baja la distancia o quita tipos."
        )
    manual = [w for w in p.waypoints if w["source"] == "manual"]
    p.waypoints = sorted(manual + located, key=lambda w: w["km"])
    p.waypoint_kinds = kinds
    p.max_distance_m = data.max_distance_m
    return await _save(session, p)


async def add_waypoint(session: AsyncSession, plan_id: int, data: WaypointIn) -> PlanDetail:
    p = await _get(session, plan_id)
    at, dist = await asyncio.to_thread(route.project, p.points, _km(p), data.lat, data.lon)
    w = {
        "id": f"m:{secrets.token_hex(4)}",
        "kind": data.kind,
        "name": data.name.strip(),
        "lat": round(data.lat, 6),
        "lon": round(data.lon, 6),
        "km": round(at, 3),
        "distance_m": round(dist),
        "source": "manual",
    }
    p.waypoints = sorted([*p.waypoints, w], key=lambda x: x["km"])
    return await _save(session, p)


async def delete_waypoint(session: AsyncSession, plan_id: int, waypoint_id: str) -> PlanDetail:
    p = await _get(session, plan_id)
    left = [w for w in p.waypoints if w["id"] != waypoint_id]
    if len(left) == len(p.waypoints):
        raise NotFound("Ese waypoint ya no está en la planificación.")
    p.waypoints = left
    return await _save(session, p)


async def clear_waypoints(session: AsyncSession, plan_id: int) -> PlanDetail:
    p = await _get(session, plan_id)
    p.waypoints = []
    p.waypoint_kinds = []
    return await _save(session, p)


# ── GPX ─────────────────────────────────────────────────────────────────────
def _gpx(p: Plan, stage: int | None) -> tuple[str, bytes]:
    km = _km(p)
    infos = route.stages(p.points, km, p.cuts)
    if stage is not None and not 1 <= stage <= len(infos):
        raise NotFound(f"La etapa {stage} no existe: hay {len(infos)}.")
    chosen = [s for s in infos if stage is None or s.n == stage]
    parts = []
    for s in chosen:
        day = p.start_date + timedelta(days=s.n - 1) if p.start_date else None
        parts.append(
            route.GpxStage(
                name=route.stage_title(s.n, day),
                description=f"{s.distance_km:.1f} km, +{s.gain_m:.0f} m / -{s.loss_m:.0f} m",
                points=route.slice_route(p.points, km, s.start_km, s.end_km),
            )
        )
    lo, hi = chosen[0].start_km, chosen[-1].end_km
    waypoints = [
        route.GpxWaypoint(
            name=w["name"],
            lat=w["lat"],
            lon=w["lon"],
            kind_label=osm.KINDS[w["kind"]].label,
            symbol=osm.KINDS[w["kind"]].symbol,
        )
        for w in p.waypoints
        if lo <= w["km"] <= hi
    ]
    title = p.name if stage is None else f"{p.name} · {route.stage_title(stage, None)}"
    suffix = "" if stage is None else f"-etapa-{stage}"
    return f"{route.file_slug(p.name)}{suffix}.gpx", route.to_gpx(title, parts, waypoints)


async def export_gpx(session: AsyncSession, plan_id: int, stage: int | None) -> tuple[str, bytes]:
    """(nombre de fichero, GPX). Sin `stage`, todas las etapas en un fichero, un track por etapa."""
    return await asyncio.to_thread(_gpx, await _get(session, plan_id), stage)
