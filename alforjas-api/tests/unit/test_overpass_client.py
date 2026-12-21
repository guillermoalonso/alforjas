"""El cliente de Overpass pasa al siguiente servidor si uno está saturado o averiado."""

import httpx
import pytest

from alforjas.core.errors import BadInput, Unavailable
from alforjas.services.osm import OverpassClient

OK = {"elements": [{"type": "node", "id": 1, "lat": 40.0, "lon": -3.0, "tags": {}}]}


def client(answers: dict[str, httpx.Response | Exception], asked: list[str]) -> OverpassClient:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        asked.append(host)
        assert request.headers["user-agent"].startswith("alforjas/")
        answer = answers[host]
        if isinstance(answer, Exception):
            raise answer
        return answer

    urls = [f"https://{h}/api/interpreter" for h in answers]
    return OverpassClient(urls, transport=httpx.MockTransport(handler))


async def test_skips_busy_broken_and_unreachable_servers() -> None:
    asked: list[str] = []
    c = client(
        {
            "saturado": httpx.Response(502, text="at capacity"),
            "averiado": httpx.Response(200, text="<html>Error: runtime error: open64</html>"),
            "caido": httpx.ConnectError("sin red"),
            "bueno": httpx.Response(200, json=OK),
        },
        asked,
    )
    assert await c.run("[out:json];") == OK
    assert asked == ["saturado", "averiado", "caido", "bueno"]


async def test_all_down_is_explained() -> None:
    c = client({"a": httpx.Response(429), "b": httpx.Response(504)}, [])
    with pytest.raises(Unavailable, match="saturado"):
        await c.run("[out:json];")


async def test_too_big_query_stops_at_once() -> None:
    asked: list[str] = []
    remark = {
        "elements": [],
        "remark": 'runtime error: Query timed out in "query" at line 3 after 91 seconds.',
    }
    c = client({"a": httpx.Response(200, json=remark), "b": httpx.Response(200, json=OK)}, asked)
    with pytest.raises(BadInput, match="demasiado grande"):
        await c.run("[out:json];")
    assert asked == ["a"]
