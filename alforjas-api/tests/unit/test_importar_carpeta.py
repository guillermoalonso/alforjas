"""Carga masiva: qué GPX de una carpeta acaban juntos en un viaje y cuáles se quedan fuera."""

from datetime import datetime, timedelta
from pathlib import Path

from alforjas.domain import gpx
from tests.factories import make_gpx
from tests.script_importar import START, ride, tool


def point(lat: float, lon: float, when: datetime) -> str:
    return f'<trkpt lat="{lat}" lon="{lon}"><time>{when:%Y-%m-%dT%H:%M:%SZ}</time></trkpt>'


def names(trips: list) -> list[list[str]]:
    return [[r.filename for r in trip] for trip in trips]


def test_consecutive_days_that_chain_are_one_trip() -> None:
    rides = [
        ride("d2", 1, lat0=42.54),  # empieza donde acabó d1
        ride("d1", 0),
        ride("lejos", 2, lat0=45.0),  # al día siguiente, pero a cientos de km
        ride("otro_dia", 10),
    ]
    trips = tool.group(rides)
    assert names(trips) == [["d1", "d2"], ["lejos"], ["otro_dia"]]
    assert tool.title_for(trips[0]) == "2 días desde Etapa · junio 2025"
    assert tool.title_for(trips[2]) == "Etapa · 11 junio 2025"


def test_going_and_coming_back_is_a_circular_trip() -> None:
    trips = tool.group([ride("ida", 0), ride("vuelta", 1, km=-60, lat0=42.54)])
    assert names(trips) == [["ida", "vuelta"]]
    assert tool.title_for(trips[0]) == "Circular desde Etapa · junio 2025"


def test_two_loops_from_home_on_consecutive_days_are_two_outings() -> None:
    def loop(name: str, day: int):
        points = "".join(
            point(lat, -1.0, START + timedelta(days=day, hours=h)) for h, lat in enumerate((42.0, 42.2, 42.0))
        )
        data = f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{points}</trkseg></trk></gpx>'
        return tool.read_ride(name, data.encode())

    assert names(tool.group([loop("sabado", 0), loop("domingo", 1)])) == [["sabado"], ["domingo"]]


def test_same_ride_recorded_twice_is_uploaded_once() -> None:
    whole = ride("entera", 0, km=100, hours=8)
    half = ride("media", 0, km=50, hours=4)  # mismo camino a la misma hora
    elsewhere = ride("otra", 0, km=50, hours=4, lat0=44.0)
    kept, skipped = tool.drop_duplicates([half, whole, elsewhere])
    assert sorted(r.filename for r in kept) == ["entera", "otra"]
    assert skipped == [("media", "es la misma salida que entera, grabada dos veces")]


def test_forgotten_recording_weeks_later_is_trimmed() -> None:
    later = START + timedelta(days=19)
    stray = point(40.400, -3.76, later) + point(40.402, -3.76, later + timedelta(minutes=1))
    data = make_gpx(START, 4, 55).replace(b"</trkseg>", stray.encode() + b"</trkseg>")
    # Como exporta Garmin Connect: prefijos «ns2», «ns3», que ElementTree reserva para sí.
    data = data.replace(
        b'creator="test"',
        b'creator="test" xmlns:ns3="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"',
    ).replace(b"</ele>", b"</ele><extensions><ns3:atemp>21</ns3:atemp></extensions>", 1)
    assert gpx.parse_gpx(data, "g.gpx").distance_km > 200  # sin recortar, el salto cuenta como recorrido

    trimmed = tool.read_ride("g.gpx", data)
    assert trimmed.note == "se quita un resto suelto grabado el 20/06/2025"
    track = gpx.parse_gpx(trimmed.data, "g.gpx")  # el servidor sigue entendiendo el fichero
    assert abs(track.distance_km - 55) < 0.5
    assert len(track.points) == 200 and track.name == "Etapa"


def test_load_reports_what_it_cannot_group(tmp_path: Path) -> None:
    (tmp_path / "bien.gpx").write_bytes(make_gpx(START, 4, 55))
    (tmp_path / "copia.GPX").write_bytes(make_gpx(START, 4, 55))
    (tmp_path / "sin_horas.gpx").write_bytes(make_gpx(None, 0, 55))
    (tmp_path / "roto.gpx").write_bytes(b"<nope")
    (tmp_path / "notas.txt").write_text("no es una ruta")

    rides, skipped = tool.load(tmp_path)
    assert [r.filename for r in rides] == ["bien.gpx"]
    assert [name for name, _ in skipped] == ["copia.GPX", "roto.gpx", "sin_horas.gpx"]


def test_trip_already_in_the_app_is_detected() -> None:
    trip = [ride("d1", 0)]
    same = {"title": "Pirineo", "start_time": START.isoformat(), "end_time": START.isoformat()}
    other = {**same, "start_time": "2024-01-01T00:00:00Z", "end_time": "2024-01-02T00:00:00Z"}
    assert tool.already_there(trip, [other]) is None
    assert tool.already_there(trip, [other, same]) == "Pirineo"
