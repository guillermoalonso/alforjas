"""Datos de prueba: GPX sintéticos y fotos con EXIF, generados en memoria."""

import io
from datetime import datetime, timedelta

from PIL import Image


def make_gpx(
    start: datetime | None,
    hours: float,
    km: float,
    lat0: float = 42.0,
    lon0: float = -1.0,
    n: int = 200,
    ele0: float | None = 400,
    climb: float = 300,
    name: str = "Etapa",
    sensors: str = "",
) -> bytes:
    """Traza recta hacia el norte de `km` km. Sin `start`, sin horas; sin `ele0`, sin altitud.

    `sensors`: XML dentro de la extensión de Garmin, igual en todos los puntos (`<gpxtpx:hr>120</gpxtpx:hr>`).
    """
    ext = (
        f"<extensions><gpxtpx:TrackPointExtension>{sensors}</gpxtpx:TrackPointExtension></extensions>"
        if sensors
        else ""
    )
    dlat = km / 111.2
    pts = []
    for i in range(n):
        f = i / (n - 1)
        ele = f"<ele>{ele0 + climb * f:.1f}</ele>" if ele0 is not None else ""
        tm = (
            f"<time>{(start + timedelta(hours=hours * f)).strftime('%Y-%m-%dT%H:%M:%SZ')}</time>"
            if start
            else ""
        )
        pts.append(f'<trkpt lat="{lat0 + dlat * f:.6f}" lon="{lon0:.6f}">{ele}{tm}{ext}</trkpt>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="test" '
        'xmlns="http://www.topografix.com/GPX/1/1" '
        'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">'
        f"<trk><name>{name}</name><type>cycling</type><trkseg>" + "".join(pts) + "</trkseg></trk></gpx>"
    ).encode()


def make_jpeg(
    taken: datetime | None = None,
    offset: str | None = "+00:00",
    gps: tuple[float, float] | None = None,
    size: tuple[int, int] = (800, 600),
) -> bytes:
    img = Image.new("RGB", size, (40, 110, 170))
    exif = Image.Exif()
    if taken:
        exif.get_ifd(0x8769)[36867] = taken.strftime("%Y:%m:%d %H:%M:%S")
        if offset:
            exif.get_ifd(0x8769)[36881] = offset
    if gps:
        lat, lon = gps

        def dms(v: float) -> tuple[float, float, float]:
            v = abs(v)
            d = int(v)
            m = int((v - d) * 60)
            return (float(d), float(m), round(((v - d) * 60 - m) * 60, 4))

        g = exif.get_ifd(0x8825)
        g[1] = "N" if lat >= 0 else "S"
        g[2] = dms(lat)
        g[3] = "E" if lon >= 0 else "W"
        g[4] = dms(lon)
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()
