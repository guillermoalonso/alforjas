# Alforjas · API

Backend de [Alforjas](../alforjas-web): tus viajes en bici a partir de GPX, con fotos ubicadas
automáticamente, paradas y búsqueda por significado en tus diarios, sin LLM ni servicios externos.

FastAPI asíncrono · PostgreSQL 17 + pgvector · SQLAlchemy 2 · Alembic · uv · Docker · sin servicios de pago.

> Proyecto de aprendizaje construido por fases. La hoja de ruta, lo que se aprende en cada fase y
> ejercicios para practicar están en **[docs/FASES.md](docs/FASES.md)**.

## Arrancar en local

Necesitas [uv](https://docs.astral.sh/uv/) y Docker.

```bash
make install                 # dependencias
make model                   # modelo de búsqueda (~125 MB, una vez)
make db                      # Postgres con pgvector en localhost:5432
cp .env.example .env
uv run alforjas hash-password   # → ADMIN_PASSWORD_HASH en .env
uv run alforjas secret-key      # → SECRET_KEY en .env
make migrate
make dev                     # http://localhost:8000/api/docs
```

Con el frontend en modo real: en `alforjas-web`, `BACKEND_URL=http://localhost:8000 npm run dev`.

## Todo en Docker

```bash
cp .env.example .env   # y rellénalo
docker compose up -d --build
```

Compose levanta Postgres, aplica las migraciones en un contenedor de un solo uso y arranca la API
en `127.0.0.1:8000`. Delante pon Caddy (o el proxy que uses) con HTTPS.

Para un servidor con HTTPS y el frontend en Vercel: **[deploy/README.md](deploy/README.md)** (Compose) o
**[deploy/k8s/README.md](deploy/k8s/README.md)** (k3s, lo que usa producción).

## Búsqueda

`GET /api/search?q=dónde dormimos` busca en diarios, fichas y paradas por significado y por palabras
([ADR 0005](docs/adr/0005-busqueda-sin-llm.md)). El índice se actualiza solo al guardar. Si ya tenías
datos antes de esta versión, créalo una vez:

```bash
uv run alforjas reindex                        # en local
docker compose run --rm api alforjas reindex   # en Docker
```

## Asistentes (MCP)

La API puede ofrecer tus viajes a un asistente como Claude Code, **solo para leer**. Está apagado hasta
que pongas en `.env` un `MCP_TOKEN` (`uv run alforjas secret-key` genera uno) y reinicies. Después, en el
ordenador donde uses Claude Code:

```bash
read -rsp "Token: " T; echo
claude mcp add --scope user --transport http alforjas http://localhost:8000/mcp \
  --header "Authorization: Bearer $T"
unset T
```

Pregúntale «¿dónde dormimos en el Pirineo?». Lo que lea de tus diarios se envía al proveedor del modelo
que uses. El porqué del diseño, en el [ADR 0006](docs/adr/0006-servidor-mcp.md).

## Observabilidad

Métricas, trazas y logs en tu ordenador (hacen falta ~1,5 GB de RAM libres), con `.env` ya relleno:

```bash
docker compose -f docker-compose.yml -f observability/compose.yml up -d --build
```

| Dónde | Qué |
|---|---|
| <http://localhost:3001> | Grafana: el panel y los logs, con enlace a la traza de cada petición |
| <http://localhost:16686> | Jaeger: en qué se va el tiempo de una petición, consulta a consulta |
| <http://localhost:9090/alerts> | Prometheus: las alertas |

La API no mide nada hacia fuera hasta que pones `METRICS_TOKEN` u `OTLP_TRACES_ENDPOINT`; este Compose los
pone por ti. Para ver también el servidor: [deploy/README.md](deploy/README.md#métricas-opcional). El
porqué del diseño, en el [ADR 0007](docs/adr/0007-observabilidad.md).

## Datos del GPX

De cada etapa se calculan tiempos, velocidad, altitud, mayor subida y paradas largas; con los sensores que
traiga el fichero, también pulso, temperatura, cadencia y potencia. Garmin no incluye en el GPX calorías,
modelo del aparato ni zonas de esfuerzo: eso solo va en el FIT. Para viajes anteriores a esta versión:

```bash
uv run alforjas recompute                        # en local
docker compose run --rm api alforjas recompute   # en Docker
```

## Carga masiva

Para subir de golpe una carpeta de GPX (por ejemplo, un histórico exportado de Garmin Connect):

```bash
python3 scripts/importar_carpeta.py ~/gpx --solo-plan   # enseña los viajes que saldrían
python3 scripts/importar_carpeta.py ~/gpx               # los sube; pide la contraseña de la app
```

¿Ya tenías los viajes y quieres añadirles el pulso o la temperatura? `--completar` los saca de los mismos
GPX sin tocar diario, fotos ni paradas.

Junta en un viaje los días seguidos en los que se sale cerca de donde se llegó, se salta las salidas
grabadas dos veces y no duplica lo que ya está en la app. Solo necesita el `python3` del sistema.
Guarda los GPX **fuera del repositorio**: dicen por dónde y desde dónde sales.

## Calidad

```bash
make check   # ruff (lint + formato) · mypy estricto · pytest contra Postgres
```

[![API](https://github.com/guillermoalonso/alforjas/actions/workflows/api.yml/badge.svg)](https://github.com/guillermoalonso/alforjas/actions/workflows/api.yml)

GitHub Actions ejecuta lo mismo en cada PR (más `alembic check`, que falla si falta una migración) y
construye la imagen para amd64 y arm64, la escanea con Trivy y la publica en GHCR al fusionar en `main`.
Los workflows están en [`.github/workflows`](../.github/workflows); el porqué, en
[ADR 0004](docs/adr/0004-ci-cd-con-github-actions.md).

```bash
docker pull ghcr.io/guillermoalonso/alforjas-api:main     # la rama principal
docker pull ghcr.io/guillermoalonso/alforjas-api:1.0.0    # una versión (tag v1.0.0)
```

## Estructura

```
src/alforjas/
  api/routes/   auth, trips, photos, pois, plans, health
  services/     casos de uso
  domain/       GPX, perfil y EXIF (funciones puras)
  db/           modelos SQLAlchemy y sesión
  core/         configuración, seguridad, logs, métricas y trazas, errores
  mcp_server.py herramientas de solo lectura para asistentes
migrations/     Alembic
observability/  Prometheus, Grafana, Loki y Jaeger para tu ordenador
tests/          unit/ (sin BD) y api/ (contra Postgres)
docs/           FASES.md y decisiones de arquitectura (adr/)
```
