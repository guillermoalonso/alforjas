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

## Errores

Siempre `{"detail": "texto para la persona"}` en español y diciendo qué hacer
(«El fichero supera 50 MB», no «Bad request»). El frontend lo enseña sin tocarlo.
