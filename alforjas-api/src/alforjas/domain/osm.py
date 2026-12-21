"""Waypoints de OpenStreetMap para el planificador: qué etiquetas son cada tipo, la consulta a Overpass
y la lectura de su respuesta. Funciones puras: la llamada por red está en services/osm.py."""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .gpx import rdp_indices

Point2 = tuple[float, float]  # (lat, lon)


@dataclass(frozen=True)
class Kind:
    label: str
    symbol: str  # icono de Garmin para el GPX
    selectors: tuple[str, ...]  # filtros de Overpass, uno por línea de la consulta


# Los nombres coinciden con `PlanKind` en schemas.py. «otro» solo sirve para los waypoints a mano.
KINDS: dict[str, Kind] = {
    "agua": Kind(
        "Agua potable",
        "Drinking Water",
        (
            '["amenity"="drinking_water"]',
            '["man_made"="water_tap"]["drinking_water"="yes"]',
            '["natural"="spring"]["drinking_water"="yes"]',
        ),
    ),
    "camping": Kind("Camping", "Campground", ('["tourism"="camp_site"]',)),
    "supermercado": Kind("Supermercado", "Shopping Center", ('["shop"~"^(supermarket|convenience)$"]',)),
    "restaurante": Kind(
        "Bar/Restaurante", "Restaurant", ('["amenity"~"^(restaurant|bar|cafe|pub|fast_food)$"]',)
    ),
    "albergue": Kind("Albergue", "Lodging", ('["tourism"="hostel"]',)),
    "tren": Kind("Tren", "Ground Transportation", ('["railway"~"^(station|halt)$"]',)),
    "bus": Kind("Bus", "Ground Transportation", ('["amenity"="bus_station"]', '["highway"="bus_stop"]')),
    "carga": Kind(
        "Carga para e-bikes",
        "Gas Station",
        ('["amenity"="charging_station"]["bicycle"="yes"]', '["amenity"="bicycle_charging_station"]'),
    ),
    "refugio": Kind(
        "Refugio",
        "Building",
        (
            '["tourism"~"^(alpine_hut|wilderness_hut)$"]',
            '["amenity"="shelter"]["shelter_type"!="public_transport"]',
        ),
    ),
    "taller": Kind(
        "Taller de bicicletas", "Bike Trail", ('["shop"="bicycle"]', '["amenity"="bicycle_repair_station"]')
    ),
    # De baño y gratis: zonas de baño y playas (también de río), nunca con «fee=yes».
    "bano": Kind(
        "Zona de baño",
        "Swimming Area",
        (
            '["leisure"~"^(bathing_place|swimming_area)$"]["fee"!="yes"]',
            '["natural"="beach"]["fee"!="yes"]',
        ),
    ),
    "otro": Kind("Waypoint", "Flag, Blue", ()),
}
SEARCHABLE = tuple(k for k, v in KINDS.items() if v.selectors)

MAX_QUERY_POINTS = 700  # más puntos en `around` hacen la consulta lenta en Overpass
MAX_RESULTS = 2000


@dataclass
class Found:
    osm_id: str  # «node/123», «way/456»
    kind: str
    name: str
    lat: float
    lon: float


def query_line(points: Sequence[Point2], radius_m: int) -> list[Point2]:
    """La ruta con pocos puntos para `around`: el error de simplificar se suma al radio, así que se
    simplifica con una fracción del radio y se sube la tolerancia solo si salen demasiados puntos."""
    lat0 = sum(p[0] for p in points) / len(points)
    k = math.cos(math.radians(lat0))
    xy = [(p[1] * k * 111_320, p[0] * 110_540) for p in points]
    tolerance = max(radius_m / 5, 10.0)
    while True:
        idx = rdp_indices(xy, tolerance)
        if len(idx) <= MAX_QUERY_POINTS:
            return [(round(points[i][0], 5), round(points[i][1], 5)) for i in idx]
        tolerance *= 1.5


def build_query(line: Sequence[Point2], kinds: Sequence[str], radius_m: int) -> str:
    """Una consulta de Overpass para todos los tipos: elementos a menos de `radius_m` de la línea.

    `around` con varios pares de coordenadas mide la distancia a la polilínea, no a cada punto.
    Se pide el centro de vías y áreas (`out center`) para tener una sola coordenada por elemento.
    """
    coords = ",".join(f"{lat},{lon}" for lat, lon in line)
    # Simplificar la línea aleja algún punto: se busca con un poco más de radio y luego se filtra.
    around = f"(around:{radius_m + 25},{coords})"
    lines = [f"  nwr{sel}{around};" for k in kinds for sel in KINDS[k].selectors]
    return "[out:json][timeout:90];\n(\n" + "\n".join(lines) + "\n);\nout center tags qt;"


def classify(tags: dict[str, str], kinds: Sequence[str]) -> str | None:
    """El tipo de un elemento según sus etiquetas, entre los pedidos. El primero que encaja."""
    for k in kinds:
        for sel in KINDS[k].selectors:
            if _matches(sel, tags):
                return k
    return None


def _matches(selector: str, tags: dict[str, str]) -> bool:
    for key, op, value in re.findall(r'\["([^"]+)"(!=|=|~)"([^"]*)"\]', selector):
        have = tags.get(key)
        if op == "=" and have != value:
            return False
        if op == "!=" and have == value:
            return False
        if op == "~" and (have is None or not re.search(value, have)):
            return False
    return True


def parse_response(body: dict[str, Any], kinds: Sequence[str]) -> list[Found]:
    out = []
    for el in body.get("elements", []):
        tags = el.get("tags") or {}
        kind = classify(tags, kinds)
        center = el.get("center") or el
        if kind is None or "lat" not in center or "lon" not in center:
            continue
        out.append(
            Found(
                osm_id=f"{el['type']}/{el['id']}",
                kind=kind,
                name=_name(tags, kind),
                lat=float(center["lat"]),
                lon=float(center["lon"]),
            )
        )
    return out


def _name(tags: dict[str, str], kind: str) -> str:
    for key in ("name", "name:es", "brand", "operator", "ref"):
        if tags.get(key):
            return tags[key][:200]
    return KINDS[kind].label
