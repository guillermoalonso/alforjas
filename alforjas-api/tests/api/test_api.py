"""Tests de extremo a extremo de la API contra Postgres. Comprueban también el contrato con el frontend."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from alforjas.api.deps import get_storage
from alforjas.core.config import get_settings
from tests.factories import make_gpx, make_jpeg

START = datetime(2025, 6, 1, 7, tzinfo=UTC)


def two_day_trip() -> list[tuple[str, tuple[str, bytes]]]:
    d1 = make_gpx(START, 5, 60, name="Día uno")
    d2 = make_gpx(START + timedelta(days=1), 5, 60, lat0=42.54, name="Día dos")
    return [("files", ("d2.gpx", d2)), ("files", ("d1.gpx", d1))]


async def create_trip(c: httpx.AsyncClient) -> dict:
    r = await c.post("/api/trips/import", files=two_day_trip(), data={"title": "Pirineo"})
    assert r.status_code == 200, r.text
    return r.json()


# ── Sesión ───────────────────────────────────────────────────────────────


async def test_everything_requires_session(client: httpx.AsyncClient) -> None:
    for path in ("/api/trips", "/api/photos", "/api/pois", "/api/search?q=x", "/api/auth/me"):
        assert (await client.get(path)).status_code == 401
    assert (await client.get("/api/health")).status_code == 200


async def test_wrong_password_then_rate_limit(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def no_sleep(_: float) -> None: ...

    monkeypatch.setattr("alforjas.api.routes.auth.asyncio.sleep", no_sleep)
    for _ in range(5):
        r = await client.post("/api/auth/login", json={"password": "mala"})
        assert r.status_code == 401 and r.json()["detail"] == "Contraseña incorrecta."
    assert (await client.post("/api/auth/login", json={"password": "mala"})).status_code == 429


async def test_login_cookie_is_hardened(auth: httpx.AsyncClient) -> None:
    r = await auth.post("/api/auth/logout")
    cookie = r.headers["set-cookie"].lower()
    assert "alforjas_session" in cookie


async def test_cors_allows_only_configured_origin(client: httpx.AsyncClient) -> None:
    ok = await client.options(
        "/api/trips", headers={"Origin": "https://rutas.example.com", "Access-Control-Request-Method": "GET"}
    )
    assert ok.headers["access-control-allow-origin"] == "https://rutas.example.com"
    assert ok.headers["access-control-allow-credentials"] == "true"
    bad = await client.options(
        "/api/trips", headers={"Origin": "https://malo.example.com", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in bad.headers


# ── Viajes ───────────────────────────────────────────────────────────────


async def test_import_preview_and_rules(auth: httpx.AsyncClient) -> None:
    # Una salida de un día se guarda a partir de 40 km (valor por defecto de MIN_KM).
    enough = [("files", ("m.gpx", make_gpx(START, 3, 45)))]
    r = await auth.post("/api/trips/import", files=enough, data={"dry_run": "true"})
    assert r.status_code == 200 and r.json()["eligible"] is True

    short = [("files", ("s.gpx", make_gpx(START, 2, 35)))]
    r = await auth.post("/api/trips/import", files=short, data={"dry_run": "true"})
    assert r.status_code == 200 and r.json()["eligible"] is False

    r = await auth.post("/api/trips/import", files=short)
    assert r.status_code == 422 and "Se queda corto" in r.json()["detail"]

    r = await auth.post("/api/trips/import", files=[("files", ("x.gpx", b"<nope"))])
    assert r.status_code == 400 and r.json()["detail"] == "x.gpx: no es un GPX válido."


async def test_import_list_and_detail_follow_contract(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    assert trip["title"] == "Pirineo" and trip["days"] == 2 and trip["distance_km"] > 119

    [item] = (await auth.get("/api/trips")).json()
    assert {"geometry", "profile", "photo_count"} <= item.keys()
    assert len(item["profile"]) == 160 and len(item["profile"][0]) == 2

    d = (await auth.get(f"/api/trips/{trip['id']}")).json()
    assert [s["filename"] for s in d["stages"]] == ["d1.gpx", "d2.gpx"]
    assert d["stages"][0]["start_km"] == 0 and d["stages"][1]["start_km"] == pytest.approx(60, abs=1)
    assert len(d["profile"][0]) == 4 and d["profile"][-1][0] == pytest.approx(120, abs=1.5)


async def test_update_trip(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    r = await auth.patch(
        f"/api/trips/{trip['id']}", json={"description": "Gran viaje", "rating": 5, "color": "#3BA389"}
    )
    assert r.json()["description"] == "Gran viaje" and r.json()["rating"] == 5
    r = await auth.patch(f"/api/trips/{trip['id']}", json={"color": "rojo"})
    assert r.status_code == 422 and "color" in r.json()["detail"]
    assert (await auth.get("/api/trips/999")).status_code == 404


# ── Fotos ────────────────────────────────────────────────────────────────


async def test_photos_are_located_and_served(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    files = [
        ("files", ("gps.jpg", make_jpeg(gps=(42.8, -0.9)))),
        ("files", ("hora.jpg", make_jpeg(START + timedelta(hours=2.5)))),  # a mitad del día 1
        ("files", ("sin.jpg", make_jpeg(None))),
        ("files", ("roto.jpg", b"basura")),
    ]
    res = (await auth.post(f"/api/trips/{trip['id']}/photos", files=files)).json()
    by_name = {r["file"]: r for r in res}
    assert by_name["gps.jpg"]["photo"]["location_source"] == "exif"
    assert by_name["hora.jpg"]["photo"]["location_source"] == "track"
    assert by_name["hora.jpg"]["photo"]["lat"] == pytest.approx(42 + 30 / 111.2, abs=0.01)
    assert by_name["sin.jpg"]["photo"]["lat"] is None
    assert by_name["roto.jpg"]["error"] == "roto.jpg: no es una imagen válida."

    thumb = await auth.get(by_name["gps.jpg"]["photo"]["thumb_url"])
    assert thumb.headers["content-type"] == "image/jpeg" and "private" in thumb.headers["cache-control"]

    placed = (await auth.get("/api/photos")).json()
    assert len(placed) == 2

    pid = by_name["sin.jpg"]["photo"]["id"]
    r = await auth.patch(f"/api/photos/{pid}", json={"lat": 42.3, "lon": -1.0, "caption": "Mirador"})
    assert r.json()["location_source"] == "manual" and r.json()["caption"] == "Mirador"
    r = await auth.patch(f"/api/photos/{pid}", json={"lat": 42.3})
    assert r.status_code == 400

    assert (await auth.get("/api/trips")).json()[0]["photo_count"] == 3


async def test_deleting_trip_removes_photo_files(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    res = (
        await auth.post(f"/api/trips/{trip['id']}/photos", files=[("files", ("a.jpg", make_jpeg()))])
    ).json()
    url = res[0]["photo"]["thumb_url"]
    storage = get_storage(get_settings())
    files_before = sum(1 for _ in storage.path("photos").rglob("*.jpg"))
    assert files_before >= 3  # web, miniatura y original

    assert (await auth.delete(f"/api/trips/{trip['id']}")).status_code == 200
    assert (await auth.get(url)).status_code == 404
    assert sum(1 for _ in storage.path("photos").rglob("*.jpg")) == files_before - 3


# ── Paradas ──────────────────────────────────────────────────────────────


async def test_pois_crud(auth: httpx.AsyncClient) -> None:
    trip = await create_trip(auth)
    body = {
        "kind": "alojamiento",
        "name": "Albergue",
        "lat": 42.3,
        "lon": -1.0,
        "cost": 24.5,
        "day": "2025-06-01",
    }
    poi = (await auth.post(f"/api/trips/{trip['id']}/pois", json=body)).json()
    assert poi["cost"] == 24.5 and poi["day"] == "2025-06-01"

    r = await auth.patch(f"/api/pois/{poi['id']}", json={"rating": 4, "url": "https://albergue.example.com"})
    assert r.json()["rating"] == 4 and r.json()["url"].startswith("https://")

    bad = await auth.post(f"/api/trips/{trip['id']}/pois", json={**body, "kind": "discoteca"})
    assert bad.status_code == 422

    assert len((await auth.get(f"/api/trips/{trip['id']}")).json()["pois"]) == 1
    assert (await auth.delete(f"/api/pois/{poi['id']}")).status_code == 200
    assert (await auth.get("/api/pois")).json() == []
