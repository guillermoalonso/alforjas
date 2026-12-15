"""Lectura y análisis de GPX. Funciones puras: sin base de datos ni red, fáciles de testear."""

import itertools
import math
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import gpxpy
from defusedxml import ElementTree as SafeET

from alforjas.core.errors import BadInput

EARTH_R_KM = 6371.0088
MAX_GPX_BYTES = 50 * 1024 * 1024
PROFILE_STEP_KM = 0.3
OVERVIEW_POINTS = 160

# Punto de traza: (lat, lon, altitud | None, epoch UTC | None)
Point = tuple[float, float, float | None, float | None]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(min(1.0, math.sqrt(h)))


def _epoch(t: datetime | None) -> float | None:
    if t is None:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).timestamp()


def to_dt(epoch: float | None) -> datetime | None:
    return datetime.fromtimestamp(epoch, UTC) if epoch is not None else None


@dataclass
class Track:
    """Un fichero GPX: normalmente, una etapa."""

    name: str
    filename: str
    segments: list[list[Point]] = field(default_factory=list)

    @property
    def points(self) -> list[Point]:
        return [p for seg in self.segments for p in seg]

    @property
    def distance_km(self) -> float:
        return sum(
            haversine_km(a[0], a[1], b[0], b[1]) for seg in self.segments for a, b in itertools.pairwise(seg)
        )

    @property
    def elevation_gain_m(self) -> float:
        return sum(elevation_gain([p[2] for p in seg]) for seg in self.segments)

    @property
    def times(self) -> list[float]:
        return [p[3] for p in self.points if p[3] is not None]

    @property
    def start_epoch(self) -> float | None:
        t = self.times
        return min(t) if t else None

    @property
    def end_epoch(self) -> float | None:
        t = self.times
        return max(t) if t else None


def parse_gpx(data: bytes, filename: str = "track.gpx") -> Track:
    if len(data) > MAX_GPX_BYTES:
        raise BadInput(f"{filename}: el fichero supera 50 MB.")
    try:
        # defusedxml rechaza DTD y entidades (XXE, «billion laughs») antes de que gpxpy toque el XML.
        SafeET.fromstring(data)
        gpx = gpxpy.parse(data.decode("utf-8-sig", errors="replace"))
    except Exception as exc:
        raise BadInput(f"{filename}: no es un GPX válido.") from exc

    track = Track(name="", filename=filename)
    for trk in gpx.tracks:
        track.name = track.name or (trk.name or "")
        for seg in trk.segments:
            pts = [(p.latitude, p.longitude, p.elevation, _epoch(p.time)) for p in seg.points]
            if len(pts) >= 2:
                track.segments.append(pts)
    if not track.segments:  # algunas apps exportan la ruta como <rte>
        for rte in gpx.routes:
            pts = [(p.latitude, p.longitude, p.elevation, _epoch(p.time)) for p in rte.points]
            if len(pts) >= 2:
                track.name = track.name or (rte.name or "")
                track.segments.append(pts)
    if not track.segments:
        raise BadInput(f"{filename}: el GPX no contiene ninguna traza.")
    track.name = track.name or gpx.name or filename.rsplit(".", 1)[0]
    return track


def elevation_gain(eles: list[float | None], threshold: float = 4.0) -> float:
    """Desnivel positivo con histéresis: ignora el ruido del GPS por debajo de `threshold` metros."""
    gain, ref = 0.0, None
    for e in eles:
        if e is None:
            continue
        if ref is None:
            ref = e
        elif e > ref + threshold:
            gain += e - ref
            ref = e
        elif e < ref - threshold:
            ref = e
    return gain


@dataclass
class TripAnalysis:
    tracks: list[Track]
    distance_km: float
    elevation_gain_m: float
    days: int
    has_times: bool
    start: datetime | None
    end: datetime | None
    eligible: bool
    reasons: list[str]
    rule: str
    stage_start_km: list[float]
    profile: list[list[float]]  # [km, altitud, lat, lon]
    profile_overview: list[list[float]]  # [km, altitud]


def analyze(tracks: list[Track], tz_name: str, min_km: float, min_days: int) -> TripAnalysis:
    """Ordena las etapas, calcula totales, días, perfil y si el viaje cumple el criterio."""
    tracks = sorted(tracks, key=lambda t: t.start_epoch if t.start_epoch is not None else math.inf)
    tz = ZoneInfo(tz_name)
    dates: set[date] = {datetime.fromtimestamp(t, tz).date() for tr in tracks for t in tr.times}
    # Sin marcas de tiempo, se cuenta un día por fichero (lo habitual es un GPX por etapa).
    days = len(dates) if dates else len(tracks)
    distance = sum(t.distance_km for t in tracks)
    gain = sum(t.elevation_gain_m for t in tracks)
    starts = [s for t in tracks if (s := t.start_epoch) is not None]
    ends = [e for t in tracks if (e := t.end_epoch) is not None]

    reasons = []
    if distance >= min_km:
        reasons.append(f"{distance:.0f} km")
    if days >= min_days:
        reasons.append(f"{days} días")

    stage_start_km, profile = build_profile(tracks)
    return TripAnalysis(
        tracks=tracks,
        distance_km=round(distance, 2),
        elevation_gain_m=round(gain),
        days=days,
        has_times=bool(dates),
        start=to_dt(min(starts)) if starts else None,
        end=to_dt(max(ends)) if ends else None,
        eligible=bool(reasons),
        reasons=reasons,
        rule=f"Hacen falta más de {min_km:.0f} km o {min_days} días",
        stage_start_km=stage_start_km,
        profile=profile,
        profile_overview=downsample([[p[0], p[1]] for p in profile], OVERVIEW_POINTS),
    )


def build_profile(
    tracks: list[Track], step_km: float = PROFILE_STEP_KM
) -> tuple[list[float], list[list[float]]]:
    """Perfil continuo de todas las etapas: un punto cada `step_km`, con km acumulado.

    Devuelve también el km en que empieza cada etapa. Si ningún punto tiene altitud,
    el perfil va vacío y la interfaz lo explica.
    """
    has_ele = any(p[2] is not None for t in tracks for p in t.points)
    starts: list[float] = []
    profile: list[list[float]] = []
    km = 0.0
    last_ele = 0.0
    for t in tracks:
        starts.append(round(km, 3))
        for seg in t.segments:
            prev: Point | None = None
            for p in seg:
                if prev is not None:
                    km += haversine_km(prev[0], prev[1], p[0], p[1])
                prev = p
                if p[2] is not None:
                    last_ele = p[2]
                if has_ele and (not profile or km - profile[-1][0] >= step_km):
                    profile.append([round(km, 3), round(last_ele, 1), round(p[0], 5), round(p[1], 5)])
    if has_ele and tracks:
        last = tracks[-1].segments[-1][-1]
        if profile and profile[-1][0] < km:
            profile.append([round(km, 3), round(last_ele, 1), round(last[0], 5), round(last[1], 5)])
    return starts, profile


def downsample(points: list[list[float]], n: int) -> list[list[float]]:
    if len(points) <= n:
        return points
    step = (len(points) - 1) / (n - 1)
    return [points[round(i * step)] for i in range(n)]


def rdp_indices(coords: list[tuple[float, float]], eps: float) -> list[int]:
    """Ramer–Douglas–Peucker iterativo (sin recursión: trazas de 100 000 puntos no revientan la pila)."""
    n = len(coords)
    if n < 3:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    eps2 = eps * eps
    stack = [(0, n - 1)]
    while stack:
        s, e = stack.pop()
        if e <= s + 1:
            continue
        ax, ay = coords[s]
        bx, by = coords[e]
        dx, dy = bx - ax, by - ay
        norm = dx * dx + dy * dy
        dmax, idx = -1.0, -1
        for i in range(s + 1, e):
            px, py = coords[i]
            if norm == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / norm))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > dmax:
                dmax, idx = d, i
        if dmax > eps2:
            keep[idx] = True
            stack.extend(((s, idx), (idx, e)))
    return [i for i, k in enumerate(keep) if k]


def simplify(segments: list[list[Point]], tolerance_m: float) -> list[list[list[float]]]:
    """Simplifica cada segmento con tolerancia en metros. Devuelve [[[lat, lon], ...], ...]."""
    out = []
    for seg in segments:
        k = math.cos(math.radians(sum(p[0] for p in seg) / len(seg)))
        xy = [(p[1] * k * 111_320, p[0] * 110_540) for p in seg]  # proyección local en metros
        out.append([[round(seg[i][0], 5), round(seg[i][1], 5)] for i in rdp_indices(xy, tolerance_m)])
    return out


def locate_at(
    timed: list[tuple[float, float, float]], t: float, max_gap_s: float = 1800
) -> tuple[float, float] | None:
    """Posición en la traza en el instante `t`. `timed` = [(epoch, lat, lon)] ordenado por tiempo.

    Interpola entre los dos puntos que rodean `t`. Si hay un hueco grande (la noche en el hotel),
    usa el punto más cercano siempre que esté a menos de `max_gap_s`.
    """
    if not timed:
        return None
    times = [p[0] for p in timed]
    i = bisect_left(times, t)
    if i == 0:
        return (timed[0][1], timed[0][2]) if times[0] - t <= max_gap_s else None
    if i == len(times):
        return (timed[-1][1], timed[-1][2]) if t - times[-1] <= max_gap_s else None
    a, b = timed[i - 1], timed[i]
    span = b[0] - a[0]
    if span <= max_gap_s:
        f = (t - a[0]) / span if span else 0.0
        return (a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)
    nearest = a if t - a[0] <= b[0] - t else b
    return (nearest[1], nearest[2]) if abs(nearest[0] - t) <= max_gap_s else None
