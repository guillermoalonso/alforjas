"""Planificador: lectura de GPX/KML, etapas, proyección sobre la ruta, OSM y GPX de salida."""

import gpxpy
import pytest

from alforjas.core.errors import BadInput
from alforjas.domain import osm
from alforjas.domain import plan as route
from tests.factories import make_gpx

KML = b"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">
<Document><name>Via Verde</name>
  <Placemark><name>Inicio</name><Point><coordinates>-3.0,37.0,0</coordinates></Point></Placemark>
  <Placemark><LineString><coordinates>
    -3.0,37.0,500 -3.0,37.1,520
    -3.0,37.2,480
  </coordinates></LineString></Placemark>
  <Placemark><gx:Track>
    <gx:coord>-3.0 37.3 470</gx:coord><gx:coord>-3.0 37.4 0</gx:coord>
  </gx:Track></Placemark>
</Document></kml>"""


def straight(km: float = 100, n: int = 101, climb: float = 0) -> list[route.RoutePoint]:
    """Recta hacia el norte de `km` km, con `n` puntos y subida constante."""
    return [[40 + km / 111.2 * i / (n - 1), -3.0, 500 + climb * i / (n - 1)] for i in range(n)]


# ── Lectura ─────────────────────────────────────────────────────────────────
def test_reads_kml_lines_in_order_and_ignores_points() -> None:
    name, pts = route.parse_route(KML, "ruta.kml")
    assert name == "Via Verde"
    assert [p[0] for p in pts] == [37.0, 37.1, 37.2, 37.3, 37.4]
    assert pts[0][2] == 500 and pts[-1][2] is None  # altitud 0 = no la sabe


def test_reads_gpx_and_rejects_garbage() -> None:
    name, pts = route.parse_route(make_gpx(None, 0, 10, name="Ida"), "ida.gpx")
    assert name == "Ida" and len(pts) == 200
    with pytest.raises(BadInput, match="no es un GPX ni un KML"):
        route.parse_route(b"hola", "x.gpx")
    with pytest.raises(BadInput, match="ninguna línea"):
        route.parse_route(b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document/></kml>', "x.kml")


def test_rejects_xml_entities() -> None:
    bomb = b'<?xml version="1.0"?><!DOCTYPE kml [<!ENTITY a "aaaa">]><kml>&a;</kml>'
    with pytest.raises(BadInput):
        route.parse_route(bomb, "x.kml")


def test_simplify_keeps_shape_and_climbs() -> None:
    pts = straight(10, 1001, climb=200)
    simple = route.simplify_route(pts)
    assert len(simple) < 100
    assert route.cumulative_km(simple)[-1] == pytest.approx(10, abs=0.01)
    # Una recta que sube a ritmo constante no necesita más puntos para conservar el desnivel.
    assert simple[-1][2] == pytest.approx(700)


# ── Etapas ──────────────────────────────────────────────────────────────────
def test_cuts_are_sorted_merged_and_kept_inside() -> None:
    assert route.normalize_cuts([60, 0.1, 30, 30.2, 99.9, 150], 100) == [30, 60]


def test_auto_cuts_by_days_and_km_per_day() -> None:
    assert route.auto_cuts(100, days=4) == [25, 50, 75]
    assert route.auto_cuts(101, km_per_day=50) == [50.5]  # 2 días, no 3 por 1 km
    assert route.auto_cuts(130, km_per_day=50) == pytest.approx([43.333, 86.667], abs=0.001)


def test_auto_cuts_move_to_a_nearby_place_to_sleep() -> None:
    # Etapas de 50 km: el camping del km 46 está dentro del 15 % (±7,5 km); el del 30, no.
    assert route.auto_cuts(100, days=2, anchors=[30, 46]) == [46]


def test_stages_measure_each_part() -> None:
    pts = straight(100, 101, climb=300)
    km = route.cumulative_km(pts)
    st = route.stages(pts, km, [40])
    assert [s.n for s in st] == [1, 2]
    assert st[0].distance_km == pytest.approx(40, abs=0.01)
    assert st[1].distance_km == pytest.approx(60, abs=0.1)
    assert st[0].gain_m == pytest.approx(120, abs=5) and st[0].loss_m == 0
    assert st[0].end == st[1].start


def test_reverse_keeps_cuts_on_the_same_place() -> None:
    pts = straight(100)
    km = route.cumulative_km(pts)
    total = km[-1]
    before = route.point_at(pts, km, 30)
    rev, cuts = route.reverse(pts, [30], total)
    after = route.point_at(rev, route.cumulative_km(rev), cuts[0])
    assert after[0] == pytest.approx(before[0], abs=1e-5)  # los cortes se guardan al metro


def test_project_finds_km_and_distance_to_the_route() -> None:
    pts = [
        [40.0, -3.0, None],
        [41.0, -3.0, None],
    ]  # una sola recta larga: hay que proyectar, no buscar vértice
    km = route.cumulative_km(pts)
    at, dist = route.project(pts, km, 40.5, -3.0 + 0.5 / 85.0)  # ~500 m al este del km ~55,6
    assert at == pytest.approx(55.6, abs=0.1)
    assert dist == pytest.approx(500, rel=0.05)


# ── OSM ─────────────────────────────────────────────────────────────────────
def test_overpass_query_has_every_kind_and_a_light_line() -> None:
    line = osm.query_line([(40 + i / 1000, -3.0 + (i % 2) / 1000) for i in range(5000)], 500)
    assert len(line) <= osm.MAX_QUERY_POINTS
    q = osm.build_query(line, ["agua", "bano"], 500)
    assert '["amenity"="drinking_water"]' in q and '["fee"!="yes"]' in q
    assert "(around:525," in q and q.endswith("out center tags qt;")


def test_classifies_and_names_overpass_elements() -> None:
    body = {
        "elements": [
            {"type": "node", "id": 1, "lat": 40.0, "lon": -3.0, "tags": {"amenity": "drinking_water"}},
            {
                "type": "way",
                "id": 2,
                "center": {"lat": 40.1, "lon": -3.0},
                "tags": {"tourism": "camp_site", "name": "El Pinar"},
            },
            {
                "type": "way",
                "id": 3,
                "center": {"lat": 40.2, "lon": -3.0},
                "tags": {"leisure": "bathing_place", "fee": "yes"},
            },
            {"type": "node", "id": 4, "lat": 40.3, "lon": -3.0, "tags": {"shop": "bakery"}},
        ]
    }
    found = osm.parse_response(body, ["agua", "camping", "bano"])
    assert [(f.osm_id, f.kind, f.name) for f in found] == [
        ("node/1", "agua", "Agua potable"),
        ("way/2", "camping", "El Pinar"),
    ]


# ── GPX de salida ───────────────────────────────────────────────────────────
def test_gpx_has_one_track_per_stage_and_waypoints() -> None:
    pts = straight(20, 21)
    km = route.cumulative_km(pts)
    parts = [
        route.GpxStage("Etapa 1", "10 km", route.slice_route(pts, km, 0, 10)),
        route.GpxStage("Etapa 2", "10 km", route.slice_route(pts, km, 10, km[-1])),
    ]
    wpt = route.GpxWaypoint("Fuente", 40.05, -3.0, "Agua potable", "Drinking Water")
    gpx = gpxpy.parse(route.to_gpx("Mi ruta", parts, [wpt]).decode())
    assert [t.name for t in gpx.tracks] == ["Etapa 1", "Etapa 2"]
    assert gpx.tracks[0].segments[0].points[-1].latitude == gpx.tracks[1].segments[0].points[0].latitude
    assert gpx.waypoints[0].name == "Fuente" and gpx.waypoints[0].symbol == "Drinking Water"


def test_file_slug() -> None:
    assert route.file_slug("Vía Verde del Aceite + Campiña!") == "via-verde-del-aceite-campina"
    assert route.file_slug("¿?") == "ruta"
