from datetime import UTC, datetime, timedelta

import pytest

from alforjas.core.errors import BadInput
from alforjas.domain import gpx
from tests.factories import make_gpx

START = datetime(2025, 6, 1, 7, tzinfo=UTC)


def test_distance_and_gain() -> None:
    t = gpx.parse_gpx(make_gpx(START, 5, 80), "a.gpx")
    assert t.distance_km == pytest.approx(80, abs=1)
    assert 290 < t.elevation_gain_m <= 300


def test_rejects_xxe() -> None:
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><gpx>&e;</gpx>'
    with pytest.raises(BadInput):
        gpx.parse_gpx(evil, "evil.gpx")


def test_rejects_empty_track() -> None:
    with pytest.raises(BadInput, match="ninguna traza"):
        gpx.parse_gpx(b'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"></gpx>', "x.gpx")


@pytest.mark.parametrize(
    ("eles", "expected"),
    [([100, 102, 99, 101, 100, 103], 0), ([100, 110, 105, 120], 25), ([None, 100, None, 150], 50)],
)
def test_elevation_hysteresis(eles: list[float | None], expected: float) -> None:
    assert gpx.elevation_gain(eles) == expected


def test_simplify_straight_line_keeps_ends() -> None:
    seg: list[gpx.Point] = [(42 + i * 0.001, -1.0, None, None) for i in range(100)]
    assert gpx.simplify([seg], 5)[0] == [[42.0, -1.0], [42.099, -1.0]]


def test_locate_interpolates_and_respects_gaps() -> None:
    timed = [(0.0, 42.0, -1.0), (100.0, 43.0, -1.0)]
    pos = gpx.locate_at(timed, 50)
    assert pos is not None and pos[0] == pytest.approx(42.5)
    assert gpx.locate_at(timed, 100 + 4000) is None
    night = [(0.0, 42.0, -1.0), (50_000.0, 43.0, -1.0)]
    assert gpx.locate_at(night, 600) == (42.0, -1.0)  # cerca del final del día 1
    assert gpx.locate_at(night, 25_000) is None  # en plena noche no hay posición fiable


def test_analyze_two_days_is_eligible_by_days() -> None:
    d2 = gpx.parse_gpx(make_gpx(START + timedelta(days=1), 4, 40, lat0=42.36), "d2.gpx")
    d1 = gpx.parse_gpx(make_gpx(START, 4, 40), "d1.gpx")
    a = gpx.analyze([d2, d1], "Europe/Madrid", 100, 2)
    assert [t.filename for t in a.tracks] == ["d1.gpx", "d2.gpx"]  # ordenadas por hora
    assert a.days == 2 and a.eligible and a.reasons == ["2 días"]
    assert a.stage_start_km[0] == 0 and a.stage_start_km[1] == pytest.approx(40, abs=0.5)


def test_analyze_short_ride_is_not_eligible() -> None:
    a = gpx.analyze([gpx.parse_gpx(make_gpx(START, 3, 60), "s.gpx")], "Europe/Madrid", 100, 2)
    assert not a.eligible and a.days == 1


def test_without_times_counts_one_day_per_file() -> None:
    tracks = [gpx.parse_gpx(make_gpx(None, 0, 30, lat0=42 + i), f"{i}.gpx") for i in range(3)]
    a = gpx.analyze(tracks, "Europe/Madrid", 100, 2)
    assert a.days == 3 and not a.has_times and a.eligible


def test_profile_is_continuous_and_overview_is_small() -> None:
    tracks = [
        gpx.parse_gpx(make_gpx(START, 5, 60, n=800), "d1.gpx"),
        gpx.parse_gpx(make_gpx(START + timedelta(days=1), 5, 60, lat0=42.54, n=800), "d2.gpx"),
    ]
    a = gpx.analyze(tracks, "Europe/Madrid", 100, 2)
    kms = [p[0] for p in a.profile]
    assert kms == sorted(kms) and kms[-1] == pytest.approx(120, abs=1.5)
    assert all(p[4] == pytest.approx(12, abs=0.5) for p in a.profile[1:200])  # 60 km en 5 h
    assert len(a.profile_overview) == gpx.OVERVIEW_POINTS and len(a.profile_overview[0]) == 2


def test_profile_empty_without_elevation() -> None:
    a = gpx.analyze([gpx.parse_gpx(make_gpx(START, 5, 120, ele0=None), "flat.gpx")], "Europe/Madrid", 100, 2)
    assert a.profile == [] and a.eligible
