# CLAUDE.md

Instrucciones para asistentes de código (Claude Code, Codex, Cursor, Copilot…) que trabajen en este
repositorio. También sirve a personas: resume cómo está hecho y qué se espera de un cambio.

## Qué es

API de Alforjas (FastAPI, Python 3.13, Postgres): viajes en bici a partir de GPX, fotos ubicadas por
EXIF o por la hora, y paradas. El frontend vive en otro repositorio (`alforjas-web`) y el contrato está
en su `CONTRATO_API.md`; aquí se refleja en `src/alforjas/schemas.py`.

## Restricción que no se negocia

**Cero coste.** No añadas dependencias, APIs ni servicios de pago (LLMs comerciales, bases
vectoriales gestionadas, SaaS de observabilidad…). Sin LLM: la búsqueda usa un modelo de embeddings
pequeño dentro de la API (ver `docs/adr/0005`). La memoria es escasa: mide antes de añadir nada pesado.

## Comandos

- `make check`: lint + tipos + tests. Tiene que pasar antes de dar un cambio por terminado.
- `make model` descarga el modelo de embeddings; `make eval` mide la calidad de la búsqueda con él.
- `make test` necesita Postgres en `TEST_DATABASE_URL` (por defecto `localhost:5432/alforjas_test`).
- `make migration m="..."` genera una migración; revísala siempre a mano antes de aceptarla.
- El CI (`.github/workflows/`) repite `make check` en cada PR y añade `alembic check`: si cambias un
  modelo sin su migración, falla. Ver `docs/adr/0004`.

## Arquitectura

```
api/       HTTP. Sin lógica de negocio: valida, inyecta y llama a un servicio.
mcp_server.py  Herramientas MCP de solo lectura. Como api/: sin lógica, llama a servicios (docs/adr/0006).
services/  Casos de uso. No importan nada de FastAPI. Lanzan errores de core/errors.py.
domain/    Funciones puras. Sin BD, red ni ficheros.
db/        Modelos SQLAlchemy 2 async. Esquema solo vía Alembic, nunca create_all.
core/      Configuración (Settings), seguridad, logs, telemetría, errores.
```

## Reglas

- Mensajes para la persona usuaria: en español, concretos y diciendo qué hacer
  («Sube como máximo 10 ficheros a la vez», no «Bad request»).
- Toda ruta nueva exige sesión (`dependencies=[Owner]`) salvo que un ADR diga lo contrario.
- Las herramientas MCP abren la BD con `_reading()` y no devuelven geometrías ni perfiles.
- CPU pesada (GPX, imágenes, embeddings) en `asyncio.to_thread`.
- Si un texto nuevo debe poder buscarse, se indexa en la misma transacción (`services/search.py`).
- Los tests no usan el modelo real: `tests/fakes.py`.
- Las trazas guardadas (`stage_track`) son la fuente: métricas y perfil se rehacen con `alforjas recompute`.
- Dinero en `Decimal`/`Numeric`. Fechas siempre con zona horaria (UTC en la BD).
- Nada de secretos en código ni en logs. Toda configuración por `Settings`.
- En métricas y trazas, nada que escriba la persona (búsquedas, parámetros de SQL, mensajes de error) ni
  etiquetas con valores sin límite, como un id (`core/telemetry.py`, `docs/adr/0007`).
- Cada cambio de comportamiento lleva su test. Los tests de API van contra Postgres real.
- Decisiones de arquitectura nuevas: `docs/adr/NNNN-titulo.md`.
- Commits con *conventional commits* (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
- En los workflows, las Actions de terceros se fijan por SHA de commit con la versión en un comentario
  (`uses: owner/action@<sha> # v1.2.3`), nunca por etiqueta. Dependabot las actualiza.
- Los workflows piden permisos mínimos (`permissions: contents: read`) y solo elevan el job que lo necesite.
- Producción es k3s (`deploy/k8s/`, `docs/adr/0008`); cada merge en `main` se despliega. Por eso las
  migraciones deben funcionar con el código anterior (añadir antes que quitar): si falla, se vuelve atrás.
- Los pods cumplen Pod Security `restricted` (sin root, disco de solo lectura salvo `/tmp` y `/data`).
  Un ajuste nuevo de `Settings` va en `deploy/k8s/base/ajustes.env`; un secreto, en `secretos.sh` y en el
  `env` del Deployment.

## Al terminar un cambio

1. `make check` en verde.
2. Si cambia el contrato con el frontend, actualiza `schemas.py` y avisa en el PR.
3. Resume en el PR qué cambió, por qué y cómo se ha probado.
