from datetime import UTC, datetime

import pytest

from alforjas.domain import gpx
from alforjas.domain.gpx import Point
from alforjas.domain.metrics import combine, measure
from tests.factories import make_gpx

START = datetime(2025, 6, 1, 7, tzinfo=UTC)
DEG_KM = 111.195  # un grado de latitud


def ride(kmh: float, minutes: int, t0: float = 0, km0: float = 0, every: int = 5, **extra) -> list[Point]:
    """Hacia el norte a velocidad constante, con un punto cada `every` segundos."""
    return [
        Point(42 + (km0 + kmh * s / 3600) / DEG_KM, -1.0, extra.pop("ele", None), t0 + s, **extra)
        for s in range(0, minutes * 60 + 1, every)
    ]


def test_moving_time_excludes_long_pause() -> None:
    first = ride(20, 60)
    second = ride(20, 30, t0=3600 + 1800, km0=20)  # media hora parado en el km 20
    m = measure([first + second])
    assert m.distance_km == pytest.approx(30, abs=0.1)
    assert m.elapsed_s == 2 * 3600 and m.moving_s == pytest.approx(5400, abs=30)
    assert m.avg_kmh == pytest.approx(20, abs=0.3) and m.max_kmh == pytest.approx(20, abs=0.3)
    [stop] = m.stops
    assert stop.minutes == 30 and stop.km == pytest.approx(20, abs=0.1)
    assert stop.start == pytest.approx(3600, abs=15)


def test_pause_between_segments_and_while_recording() -> None:
    parked = [Point(42 + 10 / DEG_KM, -1.0 + (s % 2) * 1e-5, None, 1800 + s) for s in range(1, 901)]
    apart = ride(20, 30, t0=1800 + 900 + 1200, km0=10)
    m = measure([ride(20, 30) + parked, apart])
    assert m.moving_s == pytest.approx(3600, abs=30)
    assert [s.minutes for s in m.stops] == [35]  # 15 min grabando parado + 20 sin grabar


def test_gps_jump_is_not_the_top_speed() -> None:
    points = ride(20, 30)
    points[100] = points[100]._replace(lat=points[100].lat + 0.05)
    assert (measure([points]).max_kmh or 0) < 30


def test_biggest_climb_and_descent() -> None:
    eles = [500, 900, 890, 1300, 700, 800]  # el bache de 10 m no parte la subida
    points = [Point(42 + i * 5 / DEG_KM, -1.0, e, i * 900) for i, e in enumerate(eles)]
    m = measure([points])
    assert (m.ele_min, m.ele_max, m.descent_m) == (500, 1300, 610)
    assert m.climb and (m.climb.start_km, m.climb.length_km, m.climb.gain_m) == (0, 15, 800)
    assert m.climb.grade_pct == 5.3


def test_flat_and_untimed_files_say_nothing_they_do_not_know() -> None:
    m = measure([[Point(42, -1), Point(42.1, -1)]])
    assert m.distance_km > 11
    assert (m.elapsed_s, m.avg_kmh, m.ele_max, m.hr_avg, m.climb, m.stops) == (
        None,
        None,
        None,
        None,
        None,
        [],
    )
    assert combine([m]).moving_s is None


def test_averages_weigh_time_not_points() -> None:
    slow = [Point(42 + s / 20000, -1, None, s, hr=100, cadence=0) for s in range(0, 600, 20)]
    fast = [Point(42.03 + s / 20000, -1, None, 600 + s, hr=160, cadence=80) for s in range(0, 600)]
    m = measure([slow + fast])
    assert m.hr_avg == pytest.approx(130, abs=1) and m.hr_max == 160
    assert (m.cadence_avg, m.cadence_max) == (80, 80)  # dejarse caer no baja la media


def test_combine_weighs_stages_by_time() -> None:
    a, b = measure([ride(10, 60, hr=100)]), measure([ride(30, 60, hr=140)])
    total = combine([a, b, measure([ride(20, 60)])])  # la tercera, sin pulsómetro
    assert (total.hr_avg, total.hr_max) == (120, 140)
    assert total.avg_kmh == pytest.approx(20, abs=0.2) and total.max_kmh == pytest.approx(30, abs=0.3)


def test_reads_garmin_extensions() -> None:
    sensors = "<gpxtpx:atemp>21.5</gpxtpx:atemp><gpxtpx:hr>131</gpxtpx:hr><gpxtpx:cad>78</gpxtpx:cad>"
    track = gpx.parse_gpx(make_gpx(START, 1, 10, sensors=sensors + "<power>180</power>"))
    p = track.points[0]
    assert (p.temp, p.hr, p.cadence, p.power) == (21.5, 131, 78, 180)
    assert track.activity == "cycling"
    assert gpx.build_profile([track])[1][1][5:] == [131, 21.5, 78, 180]


def test_bad_sensor_values_are_ignored() -> None:
    sensors = "<gpxtpx:atemp>nan</gpxtpx:atemp><gpxtpx:hr>0</gpxtpx:hr><gpxtpx:cad>x</gpxtpx:cad>"
    p = gpx.parse_gpx(make_gpx(START, 1, 10, sensors=sensors)).points[0]
    assert (p.temp, p.hr, p.cadence) == (None, None, None)
