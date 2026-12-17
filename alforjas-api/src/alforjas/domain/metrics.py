"""Datos de una etapa a partir de sus puntos: tiempos, velocidad, altitud y sensores. Funciones puras."""

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from .gpx import Point, elevation_gain, haversine_km

_WINDOW_S = 10  # entre dos puntos seguidos, el error del GPS pesa más que el movimiento
_STOPPED_KMH = 2.5
_MAX_KMH = 100  # por encima es un salto del GPS
_LONG_STOP_S = 10 * 60
_MAX_WEIGHT_S = 30  # un punto antes de una pausa no cuenta como media hora a esas pulsaciones
_CLIMB_DROP_M = 30  # una bajada así termina la subida
_MIN_CLIMB_M = 50


@dataclass
class Stop:
    start: float  # epoch
    minutes: int
    km: float  # dentro de la etapa


@dataclass
class Climb:
    start_km: float
    length_km: float
    gain_m: int
    grade_pct: float


@dataclass
class Metrics:
    """Todo lo que no se puede saber (GPX sin horas, sin pulsómetro…) queda en `None`."""

    distance_km: float = 0
    elapsed_s: int | None = None
    moving_s: int | None = None
    avg_kmh: float | None = None  # en movimiento
    max_kmh: float | None = None
    descent_m: int | None = None
    ele_min: int | None = None
    ele_max: int | None = None
    hr_avg: int | None = None
    hr_max: int | None = None
    temp_avg: float | None = None
    temp_min: float | None = None
    temp_max: float | None = None
    cadence_avg: int | None = None  # pedaleando: sin los ceros
    cadence_max: int | None = None
    power_avg: int | None = None
    power_max: int | None = None
    climb: Climb | None = None  # la mayor subida
    stops: list[Stop] = field(default_factory=list)  # las de más de 10 minutos


def measure(segments: Sequence[Sequence[Point]]) -> Metrics:
    points = [p for s in segments for p in s]
    m = Metrics(distance_km=round(sum(_km(a, b) for s in segments for a, b in itertools.pairwise(s)), 3))
    _times(m, segments)

    eles = [p.ele for p in points if p.ele is not None]
    if eles:
        m.ele_min, m.ele_max = round(min(eles)), round(max(eles))
        m.descent_m = round(sum(_descent(s) for s in segments))
        m.climb = _biggest_climb(segments)

    if hr := _weighted(points, "hr"):
        m.hr_avg, m.hr_max = round(_mean(hr)), round(max(v for v, _ in hr))
    if temp := _weighted(points, "temp"):
        values = [v for v, _ in temp]
        m.temp_avg, m.temp_min, m.temp_max = round(_mean(temp), 1), min(values), max(values)
    if cadence := [c for c in _weighted(points, "cadence") if c[0] > 0]:
        m.cadence_avg, m.cadence_max = round(_mean(cadence)), round(max(v for v, _ in cadence))
    if power := _weighted(points, "power"):
        m.power_avg, m.power_max = round(_mean(power)), round(max(v for v, _ in power))
    return m


def combine(stages: Sequence[Metrics]) -> Metrics:
    """El viaje entero. La mayor subida y las paradas largas se miran por etapa."""

    def top(name: str) -> list[float]:
        return [v for s in stages if (v := getattr(s, name)) is not None]

    def average(name: str) -> float | None:
        pairs = [(v, s.moving_s or 1) for s in stages if (v := getattr(s, name)) is not None]
        return _mean(pairs) if pairs else None

    def whole(value: float | None) -> int | None:
        return None if value is None else round(value)

    timed = [s for s in stages if s.moving_s]
    moving = sum(s.moving_s or 0 for s in timed)
    temp = average("temp_avg")
    return Metrics(
        distance_km=round(sum(s.distance_km for s in stages), 3),
        elapsed_s=sum(s.elapsed_s or 0 for s in timed) if timed else None,
        moving_s=moving or None,
        avg_kmh=round(sum(s.distance_km for s in timed) / moving * 3600, 1) if moving else None,
        max_kmh=max(top("max_kmh"), default=None),
        descent_m=whole(sum(top("descent_m"))) if top("descent_m") else None,
        ele_min=whole(min(top("ele_min"), default=None)),
        ele_max=whole(max(top("ele_max"), default=None)),
        hr_avg=whole(average("hr_avg")),
        hr_max=whole(max(top("hr_max"), default=None)),
        temp_avg=None if temp is None else round(temp, 1),
        temp_min=min(top("temp_min"), default=None),
        temp_max=max(top("temp_max"), default=None),
        cadence_avg=whole(average("cadence_avg")),
        cadence_max=whole(max(top("cadence_max"), default=None)),
        power_avg=whole(average("power_avg")),
        power_max=whole(max(top("power_max"), default=None)),
    )


def _km(a: Point, b: Point) -> float:
    return haversine_km(a.lat, a.lon, b.lat, b.lon)


def _mean(pairs: Sequence[tuple[float, float]]) -> float:
    return sum(v * w for v, w in pairs) / sum(w for _, w in pairs)


def _weighted(points: Sequence[Point], name: str) -> list[tuple[float, float]]:
    """(valor, segundos que vale). Garmin no graba a ritmo fijo: sin pesos, las curvas contarían más."""
    out = []
    for p, following in itertools.zip_longest(points, points[1:]):
        value = getattr(p, name)
        if value is None:
            continue
        weight = 1.0
        if following and p.epoch is not None and following.epoch is not None:
            weight = min(max(following.epoch - p.epoch, 0.1), _MAX_WEIGHT_S)
        out.append((value, weight))
    return out


def _windows(segments: Sequence[Sequence[Point]]) -> Iterator[tuple[float, float, float, float, float]]:
    """Tramos de al menos `_WINDOW_S`: (inicio, segundos, km recorridos, km en línea recta, km de etapa).

    Parado, el GPS tiembla y suma kilómetros; la línea recta es la que dice si ha habido avance.

    El hueco entre dos segmentos también es un tramo: tiempo parado.
    """
    km = 0.0
    last: float | None = None
    for segment in segments:
        timed = [p for p in segment if p.epoch is not None]
        if not timed:
            continue
        start = timed[0].epoch or 0.0
        if last is not None and start > last:
            yield last, start - last, 0.0, 0.0, km
        window_km = 0.0
        origin = timed[0]
        for a, b in itertools.pairwise(timed):
            window_km += _km(a, b)
            now = b.epoch or 0.0
            if now - start >= _WINDOW_S or (b is timed[-1] and now > start):
                yield start, now - start, window_km, _km(origin, b), km
                km += window_km
                start, window_km, origin = now, 0.0, b
        last = timed[-1].epoch


def _times(m: Metrics, segments: Sequence[Sequence[Point]]) -> None:
    moving = moved_km = fastest = 0.0
    first = last = None
    stop: list[float] | None = None  # [inicio, segundos, km]
    for start, seconds, km, straight_km, at_km in itertools.chain(_windows(segments), [(0.0,) * 5]):
        if seconds:
            first = start if first is None else first
            last = start + seconds
            kmh = straight_km / seconds * 3600
            if kmh < _STOPPED_KMH:
                stop = [stop[0], stop[1] + seconds, stop[2]] if stop else [start, seconds, at_km]
                continue
            moving += seconds
            moved_km += km
            if seconds >= _WINDOW_S and kmh <= _MAX_KMH:
                fastest = max(fastest, kmh)
        if stop and stop[1] >= _LONG_STOP_S:
            m.stops.append(Stop(stop[0], round(stop[1] / 60), round(stop[2], 1)))
        stop = None
    if first is None or last is None:
        return
    m.elapsed_s, m.moving_s = round(last - first), round(moving)
    if moving:
        m.avg_kmh = round(moved_km / moving * 3600, 1)
        m.max_kmh = round(fastest, 1) or None


def _descent(segment: Sequence[Point]) -> float:
    return elevation_gain([p.ele for p in reversed(segment)])


def _biggest_climb(segments: Sequence[Sequence[Point]]) -> Climb | None:
    best: Climb | None = None
    km = 0.0
    low = high = (0.0, 0.0)  # (km, altitud)
    started = False

    def close() -> None:
        nonlocal best
        gain, length = high[1] - low[1], high[0] - low[0]
        if gain >= _MIN_CLIMB_M and length > 0 and (best is None or gain > best.gain_m):
            best = Climb(round(low[0], 1), round(length, 1), round(gain), round(gain / length / 10, 1))

    for segment in segments:
        previous: Point | None = None
        for p in segment:
            if previous:
                km += _km(previous, p)
            previous = p
            if p.ele is None:
                continue
            here = (km, p.ele)
            if not started:
                low = high = here
                started = True
            elif p.ele > high[1]:
                high = here
            elif p.ele <= low[1] or high[1] - p.ele > _CLIMB_DROP_M:
                close()
                low = high = here
    close()
    return best
