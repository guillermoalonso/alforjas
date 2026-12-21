"""Planificador de etapas: funciones puras sobre una ruta todavía no recorrida.

Una ruta es una lista de puntos `[lat, lon, altitud | None]` en orden de marcha. Las etapas no se guardan
como trozos de ruta sino como **cortes**: los km donde empieza cada etapa a partir de la segunda. Así,
mover un corte, invertir la ruta o repartirla de nuevo no obliga a rehacer nada más.
"""

import itertools
import math
import re
import unicodedata
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import gpxpy
import gpxpy.gpx
import numpy as np
from defusedxml import ElementTree as SafeET

from alforjas.core.errors import BadInput

from .gpx import MAX_GPX_BYTES, elevation_gain, haversine_km, parse_gpx, rdp_indices

RoutePoint = list[float | None]  # [lat, lon, altitud | None]

# Al guardar se simplifica: 5 m en planta (como la geometría de los viajes) y 2 m en el perfil, para no
# perder desnivel en las rectas largas que el primer criterio deja con muy pocos puntos.
TOLERANCE_XY_M = 5.0
TOLERANCE_ELE_M = 2.0
PROFILE_POINTS = 500
MIN_STAGE_KM = 0.5  # dos cortes más cerca que esto se funden en uno
MAX_STAGES = 60


@dataclass
class StageInfo:
    n: int
    start_km: float
    end_km: float
    gain_m: float
    loss_m: float
    start: tuple[float, float]
    end: tuple[float, float]

    @property
    def distance_km(self) -> float:
        return self.end_km - self.start_km


# ── Lectura ─────────────────────────────────────────────────────────────────
def parse_route(data: bytes, filename: str) -> tuple[str, list[RoutePoint]]:
    """GPX o KML → (nombre, puntos). Varias trazas o segmentos se encadenan en el orden del fichero."""
    if len(data) > MAX_GPX_BYTES:
        raise BadInput(f"{filename}: el fichero supera 50 MB.")
    try:
        root = SafeET.fromstring(data)  # rechaza DTD y entidades antes de leer nada más
    except Exception as exc:
        raise BadInput(f"{filename}: no es un GPX ni un KML válido.") from exc
    if _local(root.tag) == "kml":
        name, points = _parse_kml(root, filename)
    else:
        track = parse_gpx(data, filename)
        name = track.name
        points = [[p.lat, p.lon, p.ele] for p in track.points]
    points = _drop_repeated(points)
    if len(points) < 2:
        raise BadInput(f"{filename}: la ruta tiene menos de dos puntos.")
    return name, points


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_kml(root: object, filename: str) -> tuple[str, list[RoutePoint]]:
    """Las líneas (`LineString`) y trazas (`gx:Track`) del KML, en orden. Los puntos sueltos no cuentan."""
    points: list[RoutePoint] = []
    name = ""
    for node in root.iter():  # type: ignore[attr-defined]
        tag = _local(node.tag)
        if tag == "name" and not name and node.text:
            name = node.text.strip()
        elif tag == "LineString":
            for child in node:
                if _local(child.tag) == "coordinates" and child.text:
                    points.extend(_kml_coords(child.text.split(), ",", filename))
        elif tag == "coord" and node.text:  # gx:Track: «lon lat alt» en cada <gx:coord>
            points.extend(_kml_coords([node.text], " ", filename))
    if not points:
        raise BadInput(f"{filename}: el KML no contiene ninguna línea (LineString o gx:Track).")
    return name or filename.rsplit(".", 1)[0], points


def _kml_coords(tuples: list[str], sep: str, filename: str) -> list[RoutePoint]:
    out: list[RoutePoint] = []
    for raw in tuples:
        parts = raw.strip().split(sep) if sep == "," else raw.split()
        try:
            lon, lat = float(parts[0]), float(parts[1])
            ele = float(parts[2]) if len(parts) > 2 else None
        except (ValueError, IndexError) as exc:
            raise BadInput(f"{filename}: hay coordenadas que no se entienden en el KML.") from exc
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise BadInput(f"{filename}: hay coordenadas fuera de rango en el KML.")
        # Muchas apps escriben altitud 0 cuando no la saben.
        out.append([lat, lon, ele if ele else None])
    return out


def _drop_repeated(points: list[RoutePoint]) -> list[RoutePoint]:
    out = points[:1]
    for p in points[1:]:
        if p[0] != out[-1][0] or p[1] != out[-1][1]:
            out.append(p)
    return out


# ── Geometría ───────────────────────────────────────────────────────────────
def cumulative_km(points: Sequence[RoutePoint]) -> list[float]:
    km = [0.0]
    for a, b in itertools.pairwise(points):
        km.append(km[-1] + haversine_km(a[0], a[1], b[0], b[1]))  # type: ignore[arg-type]
    return km


def simplify_route(points: list[RoutePoint]) -> list[RoutePoint]:
    """Menos puntos sin perder forma ni desnivel: une lo que conserva cada criterio."""
    if len(points) < 3:
        return points
    k = math.cos(math.radians(sum(p[0] for p in points) / len(points)))  # type: ignore[misc]
    xy = [(p[1] * k * 111_320, p[0] * 110_540) for p in points]  # type: ignore[operator]
    keep = set(rdp_indices(xy, TOLERANCE_XY_M))
    km = cumulative_km(points)
    with_ele = [i for i, p in enumerate(points) if p[2] is not None]
    if len(with_ele) > 2:
        profile = [(km[i] * 1000, points[i][2]) for i in with_ele]  # metros en los dos ejes
        keep.update(with_ele[j] for j in rdp_indices(profile, TOLERANCE_ELE_M))  # type: ignore[arg-type]
    return [_rounded(points[i]) for i in sorted(keep)]


def _rounded(p: RoutePoint) -> RoutePoint:
    return [round(p[0], 6), round(p[1], 6), round(p[2], 1) if p[2] is not None else None]  # type: ignore[arg-type]


def reverse(
    points: list[RoutePoint], cuts: list[float], total_km: float
) -> tuple[list[RoutePoint], list[float]]:
    """La misma ruta al revés. Los cortes siguen en el mismo sitio del mapa."""
    return points[::-1], sorted(round(total_km - c, 3) for c in cuts)


def point_at(points: Sequence[RoutePoint], km: Sequence[float], at: float) -> RoutePoint:
    """Punto interpolado en el km `at` de la ruta."""
    at = min(max(at, 0.0), km[-1])
    i = bisect_right(km, at)
    if i >= len(points):
        return list(points[-1])
    a, b = points[i - 1], points[i]
    span = km[i] - km[i - 1]
    f = (at - km[i - 1]) / span if span else 0.0
    ele = a[2] + (b[2] - a[2]) * f if a[2] is not None and b[2] is not None else (a[2] if f < 0.5 else b[2])
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, ele]  # type: ignore[operator]


def slice_route(
    points: Sequence[RoutePoint], km: Sequence[float], start: float, end: float
) -> list[RoutePoint]:
    """El tramo entre dos km, con los extremos interpolados."""
    inner = [list(points[i]) for i in range(len(points)) if start < km[i] < end]
    return [point_at(points, km, start), *inner, point_at(points, km, end)]


def project(points: Sequence[RoutePoint], km: Sequence[float], lat: float, lon: float) -> tuple[float, float]:
    """El punto de la ruta más cercano a (lat, lon): (km donde está, distancia en metros)."""
    found = project_many(points, km, [(lat, lon)])
    return found[0]


def project_many(
    points: Sequence[RoutePoint], km: Sequence[float], targets: Sequence[tuple[float, float]]
) -> list[tuple[float, float]]:
    """`project` para muchos puntos a la vez (miles de waypoints contra miles de tramos)."""
    if not targets:
        return []
    lat0 = sum(p[0] for p in points) / len(points)  # type: ignore[misc]
    kx, ky = math.cos(math.radians(lat0)) * 111_320, 110_540
    route = np.array([(p[1], p[0]) for p in points], dtype=float) * (kx, ky)
    a, b = route[:-1], route[1:]
    ab = b - a
    norm = np.maximum((ab**2).sum(axis=1), 1e-9)
    seg_km = np.asarray(km[:-1])
    seg_len = np.diff(np.asarray(km))
    out = []
    for t_lat, t_lon in targets:
        p = np.array((t_lon * kx, t_lat * ky))
        f = np.clip(((p - a) * ab).sum(axis=1) / norm, 0.0, 1.0)
        closest = a + ab * f[:, None]
        d2 = ((closest - p) ** 2).sum(axis=1)
        i = int(np.argmin(d2))
        out.append((float(seg_km[i] + seg_len[i] * f[i]), float(math.sqrt(d2[i]))))
    return out


def profile(points: Sequence[RoutePoint], km: Sequence[float]) -> list[list[float]]:
    """[[km, altitud], ...] con ~500 puntos para el gráfico. Vacío si la ruta no trae altitud."""
    pts = [[round(km[i], 3), round(p[2], 1)] for i, p in enumerate(points) if p[2] is not None]
    if len(pts) <= PROFILE_POINTS:
        return pts
    step = (len(pts) - 1) / (PROFILE_POINTS - 1)
    return [pts[round(i * step)] for i in range(PROFILE_POINTS)]


# ── Etapas ──────────────────────────────────────────────────────────────────
def normalize_cuts(cuts: Sequence[float], total_km: float) -> list[float]:
    """Ordenados, dentro de la ruta y sin dos cortes pegados (ni pegados a la salida o la llegada)."""
    out: list[float] = []
    for c in sorted(cuts):
        if MIN_STAGE_KM <= c <= total_km - MIN_STAGE_KM and (not out or c - out[-1] >= MIN_STAGE_KM):
            out.append(round(c, 3))
    if len(out) >= MAX_STAGES:
        raise BadInput(f"Como mucho {MAX_STAGES} etapas: quita algún corte.")
    return out


def auto_cuts(
    total_km: float,
    *,
    km_per_day: float | None = None,
    days: int | None = None,
    anchors: Sequence[float] = (),
) -> list[float]:
    """Reparte la ruta en etapas iguales. Si cerca de un corte hay un alojamiento (`anchors`, sus km),
    el corte se va allí: como mucho un 15 % de la etapa hacia cada lado."""
    if days is None:
        if not km_per_day:
            raise BadInput("Indica los km por día o el número de días.")
        days = max(1, math.ceil(total_km / km_per_day - 0.05))  # 5 % de margen: 101 km a 50/día son 2 días
    days = min(days, MAX_STAGES)
    length = total_km / days
    cuts: list[float] = []
    for i in range(1, days):
        target = length * i
        window = length * 0.15
        near = [a for a in anchors if abs(a - target) <= window and (not cuts or a > cuts[-1] + MIN_STAGE_KM)]
        cuts.append(min(near, key=lambda a: abs(a - target)) if near else target)
    return normalize_cuts(cuts, total_km)


def stages(points: Sequence[RoutePoint], km: Sequence[float], cuts: Sequence[float]) -> list[StageInfo]:
    bounds = [0.0, *cuts, km[-1]]
    out = []
    for n, (start, end) in enumerate(itertools.pairwise(bounds), start=1):
        part = slice_route(points, km, start, end)
        eles = [p[2] for p in part]
        first, last = part[0], part[-1]
        out.append(
            StageInfo(
                n=n,
                start_km=start,
                end_km=end,
                gain_m=elevation_gain(eles),
                loss_m=elevation_gain(eles[::-1]),
                start=(first[0], first[1]),  # type: ignore[arg-type]
                end=(last[0], last[1]),  # type: ignore[arg-type]
            )
        )
    return out


# ── Escritura ───────────────────────────────────────────────────────────────
@dataclass
class GpxWaypoint:
    name: str
    lat: float
    lon: float
    kind_label: str
    symbol: str  # icono de Garmin («Campground», «Drinking Water»…)


@dataclass
class GpxStage:
    name: str
    description: str
    points: list[RoutePoint]


def to_gpx(name: str, parts: Sequence[GpxStage], waypoints: Sequence[GpxWaypoint]) -> bytes:
    """Un GPX con un `<trk>` por etapa y los waypoints. Garmin, Komoot o Wikiloc lo abren tal cual."""
    gpx = gpxpy.gpx.GPX()
    gpx.creator = "Alforjas"
    gpx.name = name
    for w in waypoints:
        gpx.waypoints.append(
            gpxpy.gpx.GPXWaypoint(w.lat, w.lon, name=w.name, type=w.kind_label, symbol=w.symbol)
        )
    for part in parts:
        trk = gpxpy.gpx.GPXTrack(name=part.name, description=part.description)
        trk.type = "cycling"  # type: ignore[assignment]  # gpxpy anota el tipo como None
        seg = gpxpy.gpx.GPXTrackSegment()
        seg.points = [gpxpy.gpx.GPXTrackPoint(p[0], p[1], elevation=p[2]) for p in part.points]
        trk.segments.append(seg)
        gpx.tracks.append(trk)
    return gpx.to_xml(prettyprint=False).encode()


def stage_title(n: int, day: date | None) -> str:
    return f"Etapa {n}" + (f" · {day.isoformat()}" if day else "")


def file_slug(name: str) -> str:
    """Nombre de fichero seguro a partir del nombre del plan."""
    slug = re.sub(r"[^a-z0-9]+", "-", _ascii(name.lower())).strip("-")
    return slug[:60] or "ruta"


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
