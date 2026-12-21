# Contrato con la API (para el repositorio del backend)

El frontend no guarda nada: todo lo pide a una API FastAPI bajo `/api`.
Este documento recoge lo que la API debe devolver. Los tipos exactos están en `lib/types.ts`
y `lib/demo.ts` es una implementación falsa completa que sirve de referencia.

## Sesión

| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/api/auth/login` `{ "password": "…" }` | `200` y cookie de sesión `HttpOnly; Secure`. `401` con `detail` si falla, `429` si hay demasiados intentos |
| POST | `/api/auth/logout` | `200`, borra la cookie |
| GET | `/api/auth/me` | `200` con sesión, `401` sin ella. El frontend lo usa al cargar cada pantalla |

Cualquier `401` en otra ruta manda al usuario a `/login`.

### Si frontend y API están en dominios distintos

Por ejemplo, `rutas.tudominio.com` (frontend) y `api.tudominio.com` (API):

- CORS con `allow_origins=["https://rutas.tudominio.com"]` (exacto, sin `*`), `allow_credentials=True`
  y los métodos `GET, POST, PATCH, DELETE`.
- La cookie puede seguir siendo `SameSite=Strict`, porque los dos subdominios son el mismo «sitio».
- Si usas un dominio que no compartan (p. ej. `*.vercel.app` + `api.tudominio.com`), la cookie
  pasa a ser de terceros y Safari y Chrome la bloquean. Pon el frontend en un subdominio tuyo.

## Viajes

### `GET /api/trips`

Lista ordenada del más reciente al más antiguo. Además de los campos de la ficha (`TripSummary`):

```jsonc
{
  "geometry": [[[42.81, -1.64], …]],   // multilínea muy simplificada (~60 m)
  "profile": [[0, 412], [1.6, 430], …], // NUEVO: [km, altitud], ~160 puntos, para la silueta
  "photo_count": 6
}
```

### `GET /api/trips/{id}`

```jsonc
{
  …TripSummary,
  "stages": [
    { "id": 1, "name": "Hendaia – Elizondo", "filename": "dia1.gpx",
      "distance_km": 61.2, "elevation_gain_m": 980,
      "start_time": "…", "end_time": "…",
      "start_km": 0,                      // NUEVO: km acumulado donde empieza la etapa
      "geometry": [[[lat, lon], …]],      // simplificada (~5 m)
      "activity": "cycling",              // tipo de Garmin; puede venir vacío
      "garmin_url": "https://…",          // null si el fichero no es de Garmin Connect
      "metrics": Metrics }                // null en etapas sin recalcular
  ],
  "metrics": Metrics,                     // del viaje entero; null si falta el de alguna etapa
  "profile": [[0, 10, 43.36, -1.77], …],  // NUEVO: un punto cada ~300 m, ver abajo
  "photos": [Photo, …],
  "pois": [Poi, …]
}
```

Cada punto de `profile` es `[km acumulado, altitud, lat, lon, km/h, pulso, temperatura, cadencia, vatios]`.
Desde el quinto valor pueden ser `null` o faltar.

`Metrics` (en `lib/types.ts`): tiempos, velocidad, altitud, pulso, temperatura, cadencia, potencia, mayor
subida y paradas largas. Lo que el GPX no trae es `null`.

`profile` alimenta el perfil interactivo y el punto amarillo que se mueve por el mapa. Si el GPX
no tiene altitud, devuelve `[]`: la interfaz muestra un aviso en lugar del perfil.

### `POST /api/trips/import`

`multipart/form-data` con `files` (uno o varios `.gpx`) y `title`. Devuelve `TripSummary`.
Si no cumple el criterio (más de 40 km o 2 días o más), responde `422` con un `detail` legible,
que se muestra tal cual. El frontend ya calcula una vista previa en el navegador, así que
`dry_run` es opcional.

### `PATCH /api/trips/{id}` y `DELETE /api/trips/{id}`

`PATCH` acepta cualquier subconjunto de `title, description, quote, packing, region, bike, tags, rating, color` y devuelve `TripSummary`.
`packing` es la lista completa (hasta 200 textos de 100 caracteres) y sustituye a la anterior.

### `POST /api/trips/{id}/gpx`

`files` con los mismos GPX del viaje: añade los datos de sensores que falten y devuelve la ficha completa.
`400` si no son de ese viaje.

## Fotos

| Método | Ruta | |
|---|---|---|
| POST | `/api/trips/{id}/photos` | `files` (lotes de 4) y `tz` opcional. Devuelve `[{ file, photo? , error? }]` |
| GET | `/api/photos` | Fotos con ubicación de todos los viajes |
| PATCH | `/api/photos/{id}` | `{ caption }` o `{ lat, lon }` (posición manual) |
| DELETE | `/api/photos/{id}` | |

`thumb_url` y `web_url` pueden ser rutas relativas (`/api/photos/7/file/thumb`): el frontend les
antepone `NEXT_PUBLIC_API_URL`. Se sirven solo con sesión.

## Paradas (POI)

| Método | Ruta | |
|---|---|---|
| GET | `/api/pois` | Todas |
| POST | `/api/trips/{id}/pois` | `{ kind, name, description, lat, lon, day, cost, url, rating }` |
| PATCH · DELETE | `/api/pois/{id}` | |

`kind`: `alojamiento | comida | actividad | agua | taller | camping | transporte | otro`.

## Búsqueda

`GET /api/search?q=texto&limit=10` (`q` de 1 a 200 caracteres; `limit` de 1 a 30). Busca por significado y
por palabras en fichas, diarios y paradas. Devuelve, de más a menos relevante:

```jsonc
[{ "trip_id": 3, "trip_title": "Pirineo", "poi_id": 12,   // null si el resultado es del viaje
   "source": "parada", "kind": "alojamiento",             // "diario" | "parada"; kind es null en el diario
   "title": "La Era", "snippet": "Albergue municipal…",   // snippet puede venir vacío
   "score": 0.0325 }]                                     // solo para ordenar: no lo muestres
```

## Planificador de etapas

Rutas por hacer: se suben, se parten en etapas, se les añaden waypoints y se descargan en GPX. Todo
pide sesión. Las respuestas que cambian algo devuelven el plan entero (`PlanDetail`), ya recalculado.

| Método | Ruta | |
|---|---|---|
| GET | `/api/plans` | Lista: `[{ id, name, distance_km, elevation_gain_m, stage_count, start_date, updated_at }]` |
| POST | `/api/plans` | `multipart`: `file` (un `.gpx` o `.kml`, hasta 50 MB) y `name` (opcional) |
| GET · DELETE | `/api/plans/{id}` | |
| PATCH | `/api/plans/{id}` | `{ name, cuts, start_date, adults, rooms }`, todos opcionales; `start_date: null` borra la fecha |
| POST | `/api/plans/{id}/reverse` | Invierte el sentido. Los cortes y waypoints se quedan en el mismo sitio del mapa |
| POST | `/api/plans/{id}/auto-stages` | `{ km_per_day }` o `{ days }`: etapas iguales, que se acercan a campings, albergues y refugios |
| POST | `/api/plans/{id}/waypoints/search` | `{ kinds: [...], max_distance_m }` (50 a 5000). Sustituye los de OSM; los manuales se quedan |
| POST | `/api/plans/{id}/waypoints` | `{ kind, name, lat, lon }`: un waypoint a mano |
| DELETE | `/api/plans/{id}/waypoints/{wid}` | Uno (`wid` lleva `:` y `/`: codifícalo). Sin `wid`, todos |
| GET | `/api/plans/{id}/gpx` | Todas las etapas en un fichero, un `<trk>` por etapa. `?stage=N`: solo esa etapa y sus waypoints |

```jsonc
// PlanDetail
{ "id": 1, "name": "Vía Verde del Aceite", "source_filename": "ruta.kml",
  "distance_km": 128.4, "elevation_gain_m": 1240, "stage_count": 3,
  "start_date": "2027-05-01",          // null sin fecha
  "updated_at": "2026-12-21T10:00:00Z",
  "line": [[37.77, -3.79, 0.0], ...],  // [lat, lon, km] en orden de marcha
  "profile": [[0.0, 450.0], ...],      // [km, altitud]; vacío si la ruta no trae altitud
  "cuts": [42.1, 85.7],                // km donde empieza cada etapa desde la 2.ª
  "stages": [{ "n": 1, "start_km": 0, "end_km": 42.1, "distance_km": 42.1, "gain_m": 480, "loss_m": 410,
               "date": "2027-05-01", "start": [lat, lon], "end": [lat, lon] }],
  "adults": 2, "rooms": 1,
  "waypoints": [{ "id": "osm:node/123", "kind": "agua", "name": "Agua potable", "lat": 0, "lon": 0,
                  "km": 10.2, "distance_m": 35, "source": "osm" }],   // "manual" con id "m:…"
  "waypoint_kinds": ["agua", "camping"], "max_distance_m": 500 }      // la última búsqueda
```

`kind` de los waypoints: `agua | camping | supermercado | restaurante | albergue | tren | bus | carga |
refugio | taller | bano | otro` (`otro` solo a mano). Si OpenStreetMap no responde, la búsqueda da 503
con un `detail` que lo explica.

## Errores

Siempre `{"detail": "texto para la persona"}` en español y diciendo qué hacer
(«El fichero supera 50 MB», no «Bad request»). El frontend lo enseña sin tocarlo.
