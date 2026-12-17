#!/usr/bin/env python3
"""Carga masiva: sube todos los GPX de una carpeta, juntando en un viaje los días seguidos.

Solo usa la biblioteca estándar, así que se ejecuta con el `python3` del sistema:

    python3 importar_carpeta.py ~/gpx --solo-plan   # enseña los viajes que saldrían, sin subir nada
    python3 importar_carpeta.py ~/gpx               # los sube (pide la contraseña de la app)
    python3 importar_carpeta.py ~/gpx --completar   # y añade pulso, temperatura… a los que ya estaban

Dos ficheros van al mismo viaje si son del mismo día o de días seguidos y el segundo empieza cerca
de donde acabó el primero. Los originales no se tocan. Se puede repetir: lo que ya está no se duplica.
"""

import argparse
import getpass
import hashlib
import http.cookiejar
import io
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

API = "https://rutas-api.loraqua.com"
TZ = ZoneInfo("Europe/Madrid")
MAX_JOIN_KM = 30.0  # entre el final de un día y el comienzo del siguiente
LOOP_KM = 2.0  # salida y llegada a menos de esto: ruta circular
STRAY_GAP_S = 24 * 3600  # un parón así dentro de un fichero es una grabación olvidada
STRAY_KM = 1.0
MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip

Point = tuple[float, float, float]  # lat, lon, epoch


def km_between(a: Point, b: Point) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    )
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


def length_km(points: list[Point]) -> float:
    return sum(km_between(a, b) for a, b in pairwise(points))


@dataclass
class Ride:
    filename: str
    place: str
    data: bytes  # lo que se sube (sin los restos sueltos, si los había)
    points: list[Point]
    note: str = ""

    @property
    def start(self) -> datetime:
        return datetime.fromtimestamp(self.points[0][2], TZ)

    @property
    def end(self) -> datetime:
        return datetime.fromtimestamp(self.points[-1][2], TZ)

    @property
    def is_loop(self) -> bool:
        return km_between(self.points[0], self.points[-1]) <= LOOP_KM


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_ride(filename: str, data: bytes) -> Ride:
    """Lee un GPX. Lanza `ValueError` si no se puede agrupar (no es GPX o no tiene horas)."""
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("lleva una DTD, que un GPX no necesita; no se abre")
    # Sin DTD no hay entidades que expandir, y esto corre con el python del sistema, sin defusedxml.
    for _, (prefix, uri) in ET.iterparse(io.BytesIO(data), events=["start-ns"]):  # noqa: S314
        if not re.fullmatch(r"ns\d+", prefix):  # los «ns2», «ns3» de Garmin están reservados
            ET.register_namespace(prefix, uri)  # para reescribir el fichero con sus mismos prefijos
    root = ET.fromstring(data)  # noqa: S314

    found: list[tuple[ET.Element, ET.Element, Point]] = []  # (segmento, punto, valores)
    for segment in (e for e in root.iter() if _local(e.tag) == "trkseg"):
        for node in segment:
            time = next((c.text for c in node if _local(c.tag) == "time" and c.text), None)
            if _local(node.tag) == "trkpt" and time:
                epoch = datetime.fromisoformat(time.strip()).timestamp()
                found.append((segment, node, (float(node.attrib["lat"]), float(node.attrib["lon"]), epoch)))
    if len(found) < 2:
        raise ValueError("no tiene una traza con horas; súbelo a mano desde la web")
    found.sort(key=lambda f: f[2][2])

    parts = [[found[0]]]
    for previous, current in pairwise(found):
        if current[2][2] - previous[2][2] > STRAY_GAP_S:
            parts.append([])
        parts[-1].append(current)

    note = ""
    stray = [p for p in parts if length_km([f[2] for f in p]) < STRAY_KM]
    if stray and len(stray) < len(parts):
        for segment, node, _ in (f for part in stray for f in part):
            segment.remove(node)
        dates = ", ".join(sorted({f"{datetime.fromtimestamp(p[0][2][2], TZ):%d/%m/%Y}" for p in stray}))
        note = f"se quita un resto suelto grabado el {dates}"
        data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        found = [f for part in parts if part not in stray for f in part]

    name = next(
        (c.text for t in root if _local(t.tag) == "trk" for c in t if _local(c.tag) == "name" and c.text),
        Path(filename).stem,
    )
    return Ride(filename, name.removesuffix(" Ciclismo").strip(), data, [f[2] for f in found], note)


def recorded_twice(short: Ride, long: Ride) -> bool:
    """¿Es `short` la misma salida que `long`, grabada por otro aparato o a la vez?"""
    if short.points[0][2] < long.points[0][2] - 900 or short.points[-1][2] > long.points[-1][2] + 900:
        return False
    times = [p[2] for p in long.points]
    sample = short.points[:: max(1, len(short.points) // 200)]
    close = 0
    for p in sample:
        i = min(bisect_left(times, p[2]), len(times) - 1)
        close += min(km_between(p, long.points[j]) for j in (i, max(i - 1, 0))) < 0.3
    return close >= 0.9 * len(sample)


def drop_duplicates(rides: list[Ride]) -> tuple[list[Ride], list[tuple[str, str]]]:
    kept: list[Ride] = []
    skipped: list[tuple[str, str]] = []
    for ride in sorted(rides, key=lambda r: (-length_km(r.points), r.filename)):
        twin = next((k for k in kept if recorded_twice(ride, k)), None)
        if twin:
            skipped.append((ride.filename, f"es la misma salida que {twin.filename}, grabada dos veces"))
        else:
            kept.append(ride)
    return kept, skipped


def group(rides: list[Ride]) -> list[list[Ride]]:
    trips: list[list[Ride]] = []
    for ride in sorted(rides, key=lambda r: r.points[0][2]):
        previous = trips[-1][-1] if trips else None
        if (
            previous
            and (ride.start.date() - previous.end.date()).days <= 1
            and km_between(previous.points[-1], ride.points[0]) <= MAX_JOIN_KM
            # Dos vueltas circulares desde casa en días seguidos son dos salidas, no un viaje.
            and not (previous.is_loop and ride.is_loop)
        ):
            trips[-1].append(ride)
        else:
            trips.append([ride])
    return trips


def title_for(trip: list[Ride]) -> str:
    first = trip[0]
    days = len({d for r in trip for d in (r.start.date(), r.end.date())})
    month = f"{MONTHS[first.start.month - 1]} {first.start.year}"
    if days == 1:
        return f"{first.place} · {first.start.day} {month}"
    if km_between(first.points[0], trip[-1].points[-1]) <= LOOP_KM:
        return f"Circular desde {first.place} · {month}"
    return f"{days} días desde {first.place} · {month}"


class Client:
    def __init__(self, base: str) -> None:
        url = urllib.parse.urlsplit(base)
        if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1", "test"):
            raise ValueError("La dirección de la API tiene que empezar por https://")
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path: str, body: bytes | None = None, content_type: str = "") -> Any:
        headers = {"User-Agent": "alforjas-importar"}
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(self.base + path, data=body, headers=headers)  # noqa: S310
        try:
            with self.opener.open(request, timeout=600) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            try:
                detail = json.load(error)["detail"]
            except (ValueError, KeyError):
                detail = f"error {error.code} del servidor"
            raise RuntimeError(detail) from error

    def login(self, password: str) -> None:
        self.call("/api/auth/login", json.dumps({"password": password}).encode(), "application/json")

    def upload(self, title: str, trip: list[Ride]) -> None:
        self._send("/api/trips/import", trip, title)

    def complete(self, trip_id: int, trip: list[Ride]) -> None:
        self._send(f"/api/trips/{trip_id}/gpx", trip)

    def _send(self, path: str, trip: list[Ride], title: str = "") -> None:
        boundary = uuid.uuid4().hex
        head = f"--{boundary}\r\nContent-Disposition: form-data; name="
        body = bytearray(f'{head}"title"\r\n\r\n{title}\r\n'.encode() if title else b"")
        for ride in trip:
            safe = ride.filename.replace('"', "'")
            body += f'{head}"files"; filename="{safe}"\r\n'.encode()
            body += b"Content-Type: application/gpx+xml\r\n\r\n" + ride.data + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        self.call(path, bytes(body), f"multipart/form-data; boundary={boundary}")


def already_there(trip: list[Ride], existing: list[dict]) -> dict | None:
    """El viaje de la app que se solapa en el tiempo con este, si lo hay."""
    start, end = trip[0].points[0][2], max(r.points[-1][2] for r in trip)
    for other in existing:
        if other["start_time"] and other["end_time"]:
            other_start = datetime.fromisoformat(other["start_time"]).timestamp()
            other_end = datetime.fromisoformat(other["end_time"]).timestamp()
            if start <= other_end and other_start <= end:
                return other
    return None


def load(folder: Path) -> tuple[list[Ride], list[tuple[str, str]]]:
    rides: list[Ride] = []
    skipped: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for path in sorted(p for p in folder.iterdir() if p.suffix.lower() == ".gpx"):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            skipped.append((path.name, f"es idéntico a {seen[digest]}"))
            continue
        seen[digest] = path.name
        try:
            rides.append(read_ride(path.name, data))
        except (ValueError, KeyError, ET.ParseError) as error:
            skipped.append((path.name, str(error)))
    return rides, skipped


def show(trips: list[list[Ride]], skipped: list[tuple[str, str]]) -> None:
    for trip in trips:
        km = sum(length_km(r.points) for r in trip)
        files = "1 fichero" if len(trip) == 1 else f"{len(trip)} ficheros"
        print(f"  {trip[0].start:%d/%m/%Y}  {km:6.0f} km  {files:11}  {title_for(trip)}")
        for ride in trip:
            if ride.note:
                print(f"{'':14}↳ {ride.filename}: {ride.note}")
    for filename, reason in skipped:
        print(f"  No se sube {filename}: {reason}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sube a Alforjas todos los GPX de una carpeta.")
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("--api", default=API, help=f"dirección de la API (por defecto {API})")
    parser.add_argument("--solo-plan", action="store_true", help="enseña la agrupación y no sube nada")
    parser.add_argument(
        "--completar", action="store_true", help="añade los datos de los sensores a los viajes que ya están"
    )
    args = parser.parse_args(argv)
    if not args.carpeta.is_dir():
        print(f"No existe la carpeta {args.carpeta}.")
        return 1

    rides, skipped = load(args.carpeta)
    rides, repeated = drop_duplicates(rides)
    trips = group(rides)
    if not trips:
        print("No hay ningún GPX que subir en esa carpeta.")
        show([], skipped + repeated)
        return 1
    print(f"\n{len(rides)} ficheros → {len(trips)} viajes\n")
    show(trips, skipped + repeated)
    if args.solo_plan:
        return 0

    try:
        client = Client(args.api)
        client.login(getpass.getpass("\nContraseña de Alforjas: "))
        existing = client.call("/api/trips")
    except (RuntimeError, OSError, ValueError) as error:
        print(f"No se ha podido entrar: {error}")
        return 1

    pending = []
    incomplete = 0
    for trip in trips:
        if other := already_there(trip, existing):
            print(f"  Ya está en la app: {title_for(trip)} (se solapa con «{other['title']}»)", end="")
            if args.completar:
                print(" … ", end="", flush=True)
                try:
                    client.complete(other["id"], trip)
                    print("completado", end="")
                except (RuntimeError, OSError) as error:
                    incomplete += 1
                    print(f"FALLÓ: {error}", end="")
            print(".")
        else:
            pending.append(trip)
    if not pending:
        print("No queda nada por subir.")
        return 1 if incomplete else 0
    if input(f"\n¿Subir {len(pending)} viajes a {args.api}? [s/N] ").strip().lower() not in ("s", "si", "sí"):
        print("No se ha subido nada.")
        return 0

    failed = 0
    for n, trip in enumerate(pending, 1):
        title = title_for(trip)
        print(f"  [{n}/{len(pending)}] {title} … ", end="", flush=True)
        try:
            client.upload(title, trip)
            print("hecho")
        except (RuntimeError, OSError) as error:
            failed += 1
            print(f"FALLÓ: {error}")
    print(f"\nSubidos {len(pending) - failed} de {len(pending)}.")
    if failed:
        print("Puedes volver a ejecutar el comando: solo se subirán los que faltan.")
    return 1 if failed or incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
