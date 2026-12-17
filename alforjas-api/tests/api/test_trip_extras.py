"""Frase, equipaje y datos del GPX."""

from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from alforjas.db.session import get_engine
from alforjas.services.trips import recompute_all
from tests.api.test_api import create_trip
from tests.api.test_search import find
from tests.factories import make_gpx, make_jpeg

START = datetime(2025, 6, 1, 7, tzinfo=UTC)
HR = "<gpxtpx:hr>131</gpxtpx:hr>"


def two_days(sensors: str = "") -> list:
    return [
        ("files", ("activity_111.gpx", make_gpx(START, 5, 60, sensors=sensors))),
        ("files", ("d2.gpx", make_gpx(START + timedelta(days=1), 5, 60, lat0=42.54, sensors=sensors))),
    ]


async def detail(c: httpx.AsyncClient, trip_id: int) -> dict:
    return (await c.get(f"/api/trips/{trip_id}")).json()


async def test_quote_and_packing_are_saved_and_searchable(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    assert (trip["quote"], trip["packing"]) == ("", [])
    url = f"/api/trips/{trip['id']}"
    r = await auth.patch(url, json={"quote": "Un pedal y luego otro", "packing": [" Hornillo ", "Saco"]})
    assert r.json()["packing"] == ["Hornillo", "Saco"]
    assert (await detail(auth, trip["id"]))["quote"] == "Un pedal y luego otro"
    assert len(await find(auth, "hornillo")) == 1 and len(await find(auth, "pedal")) == 1

    await auth.patch(url, json={"packing": []})
    assert await find(auth, "hornillo") == []
    for bad in (
        {"packing": ["  "]},
        {"packing": ["x" * 101]},
        {"packing": ["x"] * 201},
        {"quote": "x" * 501},
    ):
        assert (await auth.patch(url, json=bad)).status_code == 422


async def test_metrics_per_stage_and_trip(auth: httpx.AsyncClient) -> None:
    trip = (await auth.post("/api/trips/import", files=two_days(HR))).json()
    d = await detail(auth, trip["id"])
    first, second = d["stages"]
    assert first["garmin_url"] == "https://connect.garmin.com/modern/activity/111"
    assert second["garmin_url"] is None and first["activity"] == "cycling"
    assert first["metrics"]["avg_kmh"] == 12 and first["metrics"]["hr_avg"] == 131
    assert d["metrics"]["moving_s"] == 10 * 3600 and d["metrics"]["hr_max"] == 131
    assert first["metrics"]["climb"]["gain_m"] == 300


async def test_old_trips_are_recomputed_and_completed(auth: httpx.AsyncClient) -> None:
    trip = (await auth.post("/api/trips/import", files=two_days())).json()
    url = f"/api/trips/{trip['id']}"
    await auth.patch(url, json={"description": "Mi diario"})
    async with get_engine().begin() as conn:  # como quedan tras la migración
        await conn.execute(text("UPDATE stage SET metrics = NULL, activity = ''"))
    assert (await detail(auth, trip["id"]))["metrics"] is None

    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        assert await recompute_all(session) == 1
    d = await detail(auth, trip["id"])
    assert d["metrics"]["avg_kmh"] == 12 and d["metrics"]["hr_avg"] is None

    r = await auth.post(f"{url}/gpx", files=two_days(HR)[:1])  # solo el primer día
    assert r.status_code == 200, r.text
    d = r.json()
    assert [s["metrics"]["hr_avg"] for s in d["stages"]] == [131, None]
    assert d["description"] == "Mi diario" and d["distance_km"] == trip["distance_km"]
    assert d["stages"][0]["activity"] == "cycling" and d["profile"][1][5] == 131

    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        await recompute_all(session)  # repetirlo no pierde lo añadido
    assert (await detail(auth, trip["id"]))["metrics"]["hr_avg"] == 131


async def test_completing_with_another_ride_is_refused(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    other = [("files", ("x.gpx", make_gpx(START + timedelta(days=90), 5, 60, sensors=HR)))]
    r = await auth.post(f"/api/trips/{trip['id']}/gpx", files=other)
    assert r.status_code == 400 and "no es de este viaje" in r.json()["detail"]
    assert (await auth.post("/api/trips/999/gpx", files=other)).status_code == 404


async def test_trip_without_times_still_accepts_photos(auth: httpx.AsyncClient) -> None:
    files = [("files", ("ruta.gpx", make_gpx(None, 0, 60)))]
    trip = (await auth.post("/api/trips/import", files=files)).json()
    photo = [("files", ("a.jpg", make_jpeg(START)))]
    [result] = (await auth.post(f"/api/trips/{trip['id']}/photos", files=photo)).json()
    assert result["photo"]["lat"] is None
    assert (await detail(auth, trip["id"]))["metrics"]["avg_kmh"] is None
