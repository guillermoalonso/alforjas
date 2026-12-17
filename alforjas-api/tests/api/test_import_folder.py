"""Lo que envía `scripts/importar_carpeta.py` lo tiene que aceptar la API tal cual."""

import httpx

from tests.script_importar import ride, tool


async def test_bulk_upload_body_is_accepted(auth: httpx.AsyncClient) -> None:
    sent: dict = {}
    client = tool.Client("http://test")
    client.call = lambda path, body=None, content_type="": sent.update(
        path=path, body=body, content_type=content_type
    )
    client.upload("Pirineo, año 2", [ride("d1.gpx", 0), ride("d2.gpx", 1, lat0=42.54)])

    r = await auth.post(sent["path"], content=sent["body"], headers={"Content-Type": sent["content_type"]})
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Pirineo, año 2" and r.json()["days"] == 2

    existing = (await auth.get("/api/trips")).json()
    found = tool.already_there([ride("d1.gpx", 0)], existing)
    assert found["title"] == "Pirineo, año 2"

    client.complete(found["id"], [ride("d1.gpx", 0)])
    assert sent["path"] == f"/api/trips/{found['id']}/gpx"
    r = await auth.post(sent["path"], content=sent["body"], headers={"Content-Type": sent["content_type"]})
    assert r.status_code == 200, r.text
