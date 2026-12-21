"""Planificador de etapas contra Postgres. Overpass se sustituye por un doble: los tests no salen a la red."""

from collections.abc import Iterator
from typing import Any

import gpxpy
import httpx
import pytest

from alforjas.api.deps import get_overpass
from alforjas.core.errors import Unavailable
from alforjas.main import app
from tests.factories import make_gpx

# make_gpx: recta de 100 km hacia el norte desde (42, -1), subiendo 300 m.
GPX = make_gpx(None, 0, 100, name="Vía Verde del Aceite", climb=300)
DLAT = 100 / 111.2


class FakeOverpass:
    def __init__(self, body: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self.body = body or {"elements": []}
        self.error = error
        self.queries: list[str] = []

    async def run(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.body


@pytest.fixture
def overpass() -> Iterator[FakeOverpass]:
    fake = FakeOverpass(
        {
            "elements": [
                # km ~45, a ~200 m de la ruta
                {
                    "type": "node",
                    "id": 1,
                    "lat": 42 + DLAT * 0.45,
                    "lon": -1.0024,
                    "tags": {"tourism": "camp_site", "name": "Camping El Olivo"},
                },
                # km ~10, en la ruta
                {
                    "type": "node",
                    "id": 2,
                    "lat": 42 + DLAT * 0.10,
                    "lon": -1.0,
                    "tags": {"amenity": "drinking_water"},
                },
                # a ~2 km: Overpass lo devuelve por el margen, pero queda fuera de los 500 m
                {
                    "type": "node",
                    "id": 3,
                    "lat": 42 + DLAT * 0.5,
                    "lon": -1.025,
                    "tags": {"amenity": "drinking_water"},
                },
            ]
        }
    )
    app.dependency_overrides[get_overpass] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_overpass, None)


async def create_plan(
    c: httpx.AsyncClient, data: bytes = GPX, filename: str = "ruta.gpx", name: str = ""
) -> dict:
    r = await c.post("/api/plans", files={"file": (filename, data)}, data={"name": name})
    assert r.status_code == 200, r.text
    return r.json()


async def test_plans_require_session(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/plans")).status_code == 401
    assert (await client.post("/api/plans", files={"file": ("r.gpx", GPX)})).status_code == 401


async def test_create_from_gpx_lists_and_reads(auth: httpx.AsyncClient) -> None:
    plan = await create_plan(auth)
    assert plan["name"] == "Vía Verde del Aceite"
    assert plan["distance_km"] == pytest.approx(100, abs=0.5)
    assert plan["elevation_gain_m"] == pytest.approx(300, abs=10)
    assert plan["stage_count"] == 1 and plan["cuts"] == []
    assert plan["line"][0][2] == 0 and plan["line"][-1][2] == pytest.approx(100, abs=0.5)
    assert plan["profile"] and plan["adults"] == 2 and plan["rooms"] == 1

    listed = (await auth.get("/api/plans")).json()
    assert [(p["id"], p["stage_count"]) for p in listed] == [(plan["id"], 1)]
    assert (await auth.get(f"/api/plans/{plan['id']}")).json()["line"] == plan["line"]


async def test_create_from_kml_with_own_name(auth: httpx.AsyncClient) -> None:
    kml = b"""<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><LineString>
      <coordinates>-3.0,37.0 -3.0,37.1 -3.0,37.2</coordinates></LineString></Placemark></Document></kml>"""
    plan = await create_plan(auth, kml, "ruta.kml", name="Circular")
    assert plan["name"] == "Circular" and plan["distance_km"] == pytest.approx(22.2, abs=0.2)
    assert plan["profile"] == []  # sin altitud


async def test_bad_files_are_explained(auth: httpx.AsyncClient) -> None:
    r = await auth.post("/api/plans", files={"file": ("ruta.gpx", b"no soy xml")})
    assert r.status_code == 400 and "no es un GPX ni un KML" in r.json()["detail"]
    tiny = make_gpx(None, 0, 0.3)
    r = await auth.post("/api/plans", files={"file": ("corta.gpx", tiny)})
    assert r.status_code == 400 and "menos de 1 km" in r.json()["detail"]


async def test_manual_stages_dates_and_travellers(auth: httpx.AsyncClient) -> None:
    plan = await create_plan(auth)
    r = await auth.patch(
        f"/api/plans/{plan['id']}",
        json={"cuts": [70, 30, 30.1], "start_date": "2027-05-01", "adults": 3, "rooms": 2, "name": "Aceite"},
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["name"] == "Aceite" and p["cuts"] == [30, 70]
    assert [s["date"] for s in p["stages"]] == ["2027-05-01", "2027-05-02", "2027-05-03"]
    assert [round(s["distance_km"]) for s in p["stages"]] == [30, 40, 30]
    assert p["stages"][0]["end"] == p["stages"][1]["start"]
    assert (p["adults"], p["rooms"]) == (3, 2)

    # Sin enviar start_date, se queda; enviándolo nulo, se borra.
    assert (await auth.patch(f"/api/plans/{plan['id']}", json={"adults": 1})).json()[
        "start_date"
    ] == "2027-05-01"
    cleared = (await auth.patch(f"/api/plans/{plan['id']}", json={"start_date": None, "cuts": []})).json()
    assert cleared["start_date"] is None and cleared["stage_count"] == 1
    assert (await auth.patch(f"/api/plans/{plan['id']}", json={"rooms": 0})).status_code == 422


async def test_auto_stages(auth: httpx.AsyncClient) -> None:
    plan = await create_plan(auth)
    by_days = (await auth.post(f"/api/plans/{plan['id']}/auto-stages", json={"days": 4})).json()
    assert by_days["stage_count"] == 4
    by_km = (await auth.post(f"/api/plans/{plan['id']}/auto-stages", json={"km_per_day": 60})).json()
    assert by_km["stage_count"] == 2
    r = await auth.post(f"/api/plans/{plan['id']}/auto-stages", json={})
    assert r.status_code == 400 and "uno de los dos" in r.json()["detail"]


async def test_reverse_flips_route_cuts_and_climbing(auth: httpx.AsyncClient) -> None:
    plan = await create_plan(auth)
    await auth.patch(f"/api/plans/{plan['id']}", json={"cuts": [30]})
    rev = (await auth.post(f"/api/plans/{plan['id']}/reverse")).json()
    assert rev["line"][0][:2] == plan["line"][-1][:2]
    assert rev["cuts"] == [pytest.approx(rev["distance_km"] - 30, abs=0.01)]
    assert rev["elevation_gain_m"] < 10  # ahora es bajada


async def test_search_waypoints_keeps_manual_ones_and_drives_auto_stages(
    auth: httpx.AsyncClient, overpass: FakeOverpass
) -> None:
    plan = await create_plan(auth)
    pid = plan["id"]
    manual = await auth.post(
        f"/api/plans/{pid}/waypoints",
        json={"kind": "otro", "name": "Casa de Ana", "lat": 42 + DLAT * 0.8, "lon": -1.0},
    )
    assert manual.status_code == 200, manual.text

    r = await auth.post(
        f"/api/plans/{pid}/waypoints/search", json={"kinds": ["camping", "agua"], "max_distance_m": 500}
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert [(w["name"], w["source"], round(w["km"])) for w in p["waypoints"]] == [
        ("Agua potable", "osm", 10),
        ("Camping El Olivo", "osm", 45),
        ("Casa de Ana", "manual", 80),
    ]
    camping = p["waypoints"][1]
    assert 150 < camping["distance_m"] < 250 and camping["id"] == "osm:node/1"
    assert p["waypoint_kinds"] == ["camping", "agua"] and p["max_distance_m"] == 500
    assert '["tourism"="camp_site"]' in overpass.queries[0]

    # Dos días de 50 km: el corte se va al camping del km 45.
    auto = (await auth.post(f"/api/plans/{pid}/auto-stages", json={"days": 2})).json()
    assert auto["cuts"] == [pytest.approx(camping["km"])]

    # Buscar de nuevo sustituye los de OSM; el manual sigue.
    overpass.body = {"elements": []}
    again = (await auth.post(f"/api/plans/{pid}/waypoints/search", json={"kinds": ["bus"]})).json()
    assert [w["name"] for w in again["waypoints"]] == ["Casa de Ana"]

    gone = (await auth.delete(f"/api/plans/{pid}/waypoints/{again['waypoints'][0]['id']}")).json()
    assert gone["waypoints"] == []
    assert (await auth.delete(f"/api/plans/{pid}/waypoints/m:nada")).status_code == 404


async def test_overpass_down_is_explained(auth: httpx.AsyncClient, overpass: FakeOverpass) -> None:
    plan = await create_plan(auth)
    overpass.error = Unavailable("OpenStreetMap no responde. Prueba de nuevo en un minuto.")
    r = await auth.post(f"/api/plans/{plan['id']}/waypoints/search", json={"kinds": ["agua"]})
    assert r.status_code == 503 and "OpenStreetMap" in r.json()["detail"]


async def test_gpx_downloads(auth: httpx.AsyncClient, overpass: FakeOverpass) -> None:
    plan = await create_plan(auth, name="Vía Verde")
    pid = plan["id"]
    await auth.patch(f"/api/plans/{pid}", json={"cuts": [30, 70], "start_date": "2027-05-01"})
    await auth.post(f"/api/plans/{pid}/waypoints/search", json={"kinds": ["camping", "agua"]})

    r = await auth.get(f"/api/plans/{pid}/gpx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/gpx+xml")
    assert 'filename="via-verde.gpx"' in r.headers["content-disposition"]
    full = gpxpy.parse(r.text)
    assert [t.name for t in full.tracks] == [
        "Etapa 1 · 2027-05-01",
        "Etapa 2 · 2027-05-02",
        "Etapa 3 · 2027-05-03",
    ]
    assert {w.name for w in full.waypoints} == {"Agua potable", "Camping El Olivo"}

    r = await auth.get(f"/api/plans/{pid}/gpx?stage=2")
    assert 'filename="via-verde-etapa-2.gpx"' in r.headers["content-disposition"]
    second = gpxpy.parse(r.text)
    assert [t.name for t in second.tracks] == ["Etapa 2 · 2027-05-02"]
    assert [w.name for w in second.waypoints] == ["Camping El Olivo"]  # km 45 está entre el 30 y el 70
    assert second.tracks[0].length_2d() / 1000 == pytest.approx(40, abs=0.5)

    assert (await auth.get(f"/api/plans/{pid}/gpx?stage=9")).status_code == 404


async def test_delete_plan(auth: httpx.AsyncClient) -> None:
    plan = await create_plan(auth)
    assert (await auth.delete(f"/api/plans/{plan['id']}")).json() == {"ok": True}
    assert (await auth.get(f"/api/plans/{plan['id']}")).status_code == 404
