# Hoja de ruta por fases

Cada fase añade una capa y se corresponde con requisitos concretos de la oferta.
Al final de cada una: `make check` en verde, un commit por fase y un apartado «Para practicar»
con ejercicios que puedes hacer tú (con o sin asistente de IA) para fijar lo aprendido.

**Regla del proyecto: cero coste.** Todo es software libre y autoalojado. Lo único de pago que
aparece es opcional: tus tokens de Claude si usas Claude Code como asistente de desarrollo.

| Fase | Qué se construye | Requisito de la oferta |
|---|---|---|
| **1. API base** ✅ | FastAPI asíncrono por capas, Postgres, Alembic, auth, tests contra BD real, Docker | Python + APIs REST + FastAPI · Docker · Git |
| **2. CI/CD** | GitHub Actions: lint, tipos, tests con Postgres de servicio, build multi-arquitectura (amd64 + arm64 para la Pi), imagen en GHCR, escaneo de vulnerabilidades con Trivy | Pipelines CI/CD · cultura DevOps |
| **3. LLM local** | Ollama en Compose, capa de proveedor detrás de un `Protocol`, borrador de crónica de etapa con salida estructurada (JSON validado con Pydantic), *prompt engineering*, evals mínimas | Consumo de APIs de LLMs · modelos open source · prompt engineering |
| **4. RAG** | Embeddings locales (`nomic-embed-text`), pgvector con índice HNSW, *chunking* de diarios y paradas, búsqueda híbrida (vector + texto completo de Postgres) | Arquitecturas RAG · bases de datos vectoriales |
| **5. Agente** | Bucle de *tool use* escrito a mano (para entenderlo) y la misma lógica en LangGraph (para comparar), herramientas de solo lectura sobre tus viajes, *streaming* por SSE | Orquestación de agentes · LangGraph |
| **6. MCP** | Servidor MCP con las mismas herramientas que el agente; usarlo desde Claude Code o cualquier cliente MCP | Agentes basados en MCP · desarrollo asistido por IA |
| **7. Observabilidad** | OpenTelemetry (trazas de petición → BD → LLM), métricas Prometheus (latencia, tokens/s del modelo local), Grafana + Loki + Jaeger en Compose | Cultura DevOps |
| **8. Kubernetes** | k3s (cabe en la Raspberry Pi), manifiestos con Kustomize, sondas, `Job` de migraciones, `Secret`s, despliegue desde CI | Orquestación de contenedores |

Transversal en todas las fases: `CLAUDE.md` con las reglas para agentes de código, ADR para cada
decisión, *conventional commits* y revisión de código (te dejo puntos de revisión en cada fase).

## Hardware para la IA local

Ollama con un modelo de 3B parámetros (p. ej. `qwen2.5:3b`, buen *tool use*) necesita unos 3 GB de RAM
libres. En una Raspberry Pi 5 de 8 GB funciona, pero despacio (unos pocos tokens por segundo).
En un portátil con 16 GB va con soltura. La fase 3 incluye cómo elegir el modelo según tu máquina.

---

## Fase 1 · API base

### Qué hay

```
src/alforjas/
  api/        HTTP: valida, inyecta dependencias, llama al servicio. Sin lógica de negocio.
  services/   Casos de uso (importar viaje, ubicar fotos…). No saben nada de HTTP.
  domain/     Funciones puras: GPX, perfil, EXIF. Sin BD ni red → tests unitarios instantáneos.
  db/         Modelos SQLAlchemy 2 asíncronos. El esquema solo cambia con migraciones.
  core/       Configuración, seguridad, logs estructurados, errores de dominio.
  storage.py  Ficheros detrás de un Protocol (hoy disco local; mañana MinIO sin tocar servicios).
```

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **Capas.** Un `NotFound` lo lanza el servicio y `main.py` lo traduce a 404. Así el mismo servicio
   lo podrá usar el agente de la fase 5 o el servidor MCP de la fase 6 sin pasar por HTTP.
2. **Async de verdad.** SQLAlchemy asíncrono con `asyncpg`. El trabajo de CPU (leer un GPX de
   50 000 puntos, redimensionar fotos) va a `asyncio.to_thread` para no bloquear el bucle de eventos.
3. **Tests contra Postgres, no SQLite.** JSONB, `CHECK`, `ON DELETE CASCADE` y `NULLS LAST` se comportan
   distinto en SQLite. Los tests aplican las migraciones de Alembic, así que también las prueban.
4. **La traza completa va en otra tabla** (`stage_track`). Listar viajes nunca la carga.
5. **Dinero en `Numeric`, nunca `float`.** `0.1 + 0.2 != 0.3`.
6. **Seguridad.** Hash PBKDF2 con 600 000 iteraciones, cookie `HttpOnly + Secure + SameSite=Strict`,
   límite de intentos, XML del GPX con `defusedxml` (XXE), fotos servidas sin EXIF, rutas de
   almacenamiento que no pueden salir de su carpeta, CORS con lista blanca.
7. **Logs JSON con `request_id`.** La base de la fase de observabilidad.

### Para practicar

1. **Endpoint de estadísticas.** `GET /api/stats` con km totales por año y el puerto más alto
   (máximo del perfil). Pista: servicio nuevo + test de API. ¿Lo calculas en SQL o en Python? Justifícalo.
2. **Migración.** Añade `Trip.country` (código ISO de 2 letras), genera la migración con
   `make migration m="..."`, revísala a mano y añade un test.
3. **Revisión de código.** Pide a tu asistente de IA que revise `services/photos.py` buscando condiciones
   de carrera y compara lo que encuentre con lo que ves tú. Una pista: ¿qué pasa si borras el viaje
   mientras se están subiendo sus fotos? ¿Qué devuelve la API y qué queda en el disco? Escribe el test
   que lo demuestre y arréglalo para que responda un 404 claro.
4. **Cobertura.** Añade `pytest-cov` y descubre qué ramas de `domain/gpx.py` no se prueban.
