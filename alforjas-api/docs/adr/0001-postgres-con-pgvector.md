# 0001 · PostgreSQL (con pgvector) como única base de datos

- Estado: aceptada
- Fecha: 2026-12-14

## Contexto

La versión anterior usaba SQLite. Las fases de IA necesitan una base vectorial para la búsqueda
semántica. Restricción del proyecto: nada de servicios de pago.

## Opciones

1. SQLite + una base vectorial aparte (Qdrant, Chroma).
2. PostgreSQL + extensión pgvector.
3. SQLite + `sqlite-vec`.

## Decisión

PostgreSQL 17 con pgvector, autoalojado en Docker.

## Consecuencias

- Una sola base de datos que copiar, migrar y vigilar. Los vectores viven junto a los datos
  y se borran con ellos (`ON DELETE CASCADE`): nada de índices vectoriales desincronizados.
- Búsqueda híbrida (vectores + texto completo de Postgres) en una sola consulta SQL.
- Coste: un contenedor más que con SQLite (unos 100 MB de RAM en reposo).
- Los tests necesitan un Postgres real (en CI, un servicio de GitHub Actions).
