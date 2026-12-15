# Alforjas · API

Backend de [Alforjas](../alforjas-web): tus viajes en bici a partir de GPX, con fotos ubicadas
automáticamente, paradas y, en las próximas fases, un asistente con IA 100 % local.

FastAPI asíncrono · PostgreSQL 17 + pgvector · SQLAlchemy 2 · Alembic · uv · Docker · sin servicios de pago.

> Proyecto de aprendizaje construido por fases. La hoja de ruta, lo que se aprende en cada fase y
> ejercicios para practicar están en **[docs/FASES.md](docs/FASES.md)**.

## Arrancar en local

Necesitas [uv](https://docs.astral.sh/uv/) y Docker.

```bash
make install                 # dependencias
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

## Calidad

```bash
make check   # ruff (lint + formato) · mypy estricto · pytest contra Postgres
```

## Estructura

```
src/alforjas/
  api/routes/   auth, trips, photos, pois, health
  services/     casos de uso
  domain/       GPX, perfil y EXIF (funciones puras)
  db/           modelos SQLAlchemy y sesión
  core/         configuración, seguridad, logs, errores
migrations/     Alembic
tests/          unit/ (sin BD) y api/ (contra Postgres)
docs/           FASES.md y decisiones de arquitectura (adr/)
```
