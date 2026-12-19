# Hoja de ruta por fases

Cada fase añade una capa y se corresponde con requisitos concretos de la oferta.
Al final de cada una: `make check` en verde, un commit por fase y un apartado «Para practicar»
con ejercicios que puedes hacer tú (con o sin asistente de IA) para fijar lo aprendido.

**Regla del proyecto: cero coste.** Todo es software libre y autoalojado. Lo único de pago que
aparece es opcional: tus tokens de Claude si usas Claude Code como asistente de desarrollo.

| Fase | Qué se construye | Requisito de la oferta |
|---|---|---|
| **1. API base** ✅ | FastAPI asíncrono por capas, Postgres, Alembic, auth, tests contra BD real, Docker | Python + APIs REST + FastAPI · Docker · Git |
| **2. CI/CD** ✅ | GitHub Actions: lint, tipos, tests con Postgres de servicio, build multi-arquitectura (amd64 + arm64 para la Pi), imagen en GHCR, escaneo de vulnerabilidades con Trivy | Pipelines CI/CD · cultura DevOps |
| ~~3. LLM local~~ (saltada) | No cabe en la VPS; ver [ADR 0005](adr/0005-busqueda-sin-llm.md) | — |
| **4. Búsqueda** ✅ | Embeddings dentro de la API, pgvector con índice HNSW, *chunking* de diarios y paradas, búsqueda híbrida (vector + texto completo de Postgres). Sin la parte generativa de RAG | Arquitecturas RAG · bases de datos vectoriales |
| **5. Agente** | Bucle de *tool use* escrito a mano (para entenderlo) y la misma lógica en LangGraph (para comparar), herramientas de solo lectura sobre tus viajes, *streaming* por SSE | Orquestación de agentes · LangGraph |
| **6. MCP** ✅ | Servidor MCP de solo lectura dentro de la API, con token propio; se usa desde Claude Code. Hecha antes que la 5, que podrá reutilizar sus servicios | Agentes basados en MCP · desarrollo asistido por IA |
| **7. Observabilidad** ✅ | OpenTelemetry (trazas de petición → BD y modelo de búsqueda), métricas Prometheus, Grafana + Loki + Jaeger en un Compose para tu ordenador | Cultura DevOps |
| **8. Kubernetes** ✅ | k3s de un nodo, manifiestos con Kustomize, sondas, migraciones en `initContainer`, `Secret`s, Pod Security `restricted`, `NetworkPolicy`, copia diaria con `CronJob`, despliegue desde CI por SSH con vuelta atrás automática | Orquestación de contenedores |

Transversal en todas las fases: `CLAUDE.md` con las reglas para agentes de código, ADR para cada
decisión, *conventional commits* y revisión de código (te dejo puntos de revisión en cada fase).

## Hardware

La API corría en una VPS de 1 CPU y menos de 1 GB de RAM; para la fase 8 pasó a 2 vCPU y 4 GB, con
20 GB de disco (el disco es ahora el límite). Sigue sin haber LLM: la fase 5 (agente) necesitaría uno,
propio en una máquina mayor o externo de pago, y eso está por decidir. La fase 6 (MCP) se ha hecho sin
él: el modelo lo pone el cliente.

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

---

## Fase 2 · CI/CD

### Qué hay

```
.github/
  workflows/
    api.yml       lint + tipos + migraciones + tests (Postgres de servicio) → imagen de la API
    web.yml       npm ci + build (incluye TypeScript)                       → imagen del frontend
    _docker.yml   reutilizable: construir amd64 → Trivy → publicar amd64+arm64 en GHCR
  dependabot.yml  PRs semanales: Actions, uv, npm e imágenes base de los Dockerfile
```

Qué ocurre y cuándo:

| Evento | Calidad | Imagen |
|---|---|---|
| PR que toca `alforjas-api/` | `api.yml` | se construye (amd64) y se escanea, **no se publica** |
| PR que toca `alforjas-web/` | `web.yml` | ídem |
| Push a `main` | el que corresponda por rutas | se publica `main` y `sha-abc1234` |
| Etiqueta `v1.2.3` | ambos | se publican `1.2.3`, `1.2`, `latest` y `sha-abc1234` (API y web a la vez) |

### Ponerlo en marcha (pasos manuales en GitHub)

1. Sube una rama y abre un PR: los workflows se ejecutan solos en la pestaña **Actions**.
2. **Paquetes.** La primera publicación crea el paquete en GHCR como *privado*. Compruébalo en tu perfil →
   Packages. Si el repositorio es privado, para hacer `docker pull` desde la Pi necesitarás
   `docker login ghcr.io` con un *personal access token* con permiso `read:packages`.
3. **Variables del frontend** (opcional): *Settings → Secrets and variables → Actions → Variables*:
   `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MIN_KM`, `NEXT_PUBLIC_MIN_DAYS`. Sin ellas, la imagen usa los
   valores por defecto del Dockerfile (API en el mismo origen, 40 km, 2 días).
4. **Protección de rama** (cuando quieras): *Settings → Branches* → exigir PR y los checks. Lee antes la
   trampa de los filtros de rutas en el [ADR 0004](adr/0004-ci-cd-con-github-actions.md).

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **El CI no inventa nada: repite lo que haces en local.** Llama a `make lint`, `make types`, `make test`.
   Si el CI y tu máquina divergen, uno de los dos está mal; así hay una sola definición de «verde».
2. **Tests contra Postgres de servicio, no contra un doble.** Misma razón que en la fase 1, ahora en la nube.
3. **`alembic check`.** Convierte la regla «el esquema solo cambia con migraciones» en algo que un
   robot hace cumplir en cada PR.
4. **Fallar pronto y barato.** El build amd64 (con caché) y el escaneo van antes del build arm64, que
   es el lento porque se emula con QEMU. Una imagen vulnerable nunca llega al registro.
5. **Permisos mínimos y sin secretos.** El `GITHUB_TOKEN` del job basta para publicar en GHCR y solo el
   job de imágenes puede escribir paquetes.
6. **Actions fijadas por SHA.** Una etiqueta (`@v4`) se puede reescribir; un SHA no. Es una defensa
   contra ataques a la cadena de suministro, y hubo uno contra la propia Action de Trivy.
7. **Un workflow reutilizable** (`workflow_call`) en vez de copiar y pegar 100 líneas en dos ficheros.

### Para practicar

1. **Rompe el pipeline a propósito.** En una rama: (a) cambia un tipo para que `mypy` falle; (b) añade una
   columna a un modelo sin migración; (c) deja `uv.lock` desactualizado. Observa qué job falla en cada caso,
   cómo se lee el error y cuánto tardas en entender qué pasó solo con el log.
2. **Caché.** Ejecuta dos veces el mismo PR y compara tiempos. Busca en el log `Cache restored` (uv) y
   `CACHED` (Docker). ¿Qué cambio en el repositorio invalidaría cada caché?
3. **Trivy.** Baja la salida de un escaneo y elige un CVE: ¿en qué paquete está, qué versión lo arregla y
   quién debe actualizarlo (tú o la imagen base)? Después razona cuándo sería legítimo un `.trivyignore`.
4. **Release.** `git tag v0.1.0 && git push origin v0.1.0`. Comprueba qué etiquetas aparecen en GHCR y
   ejecuta `docker buildx imagetools inspect ghcr.io/<tu-usuario>/alforjas-api:0.1.0` para ver las dos
   arquitecturas en un solo nombre.
5. **Prueba de humo en arm64.** Pillow-HEIF y asyncpg son extensiones nativas, lo primero que se rompe en una
   Pi. Añade a `_docker.yml` un paso que construya arm64 con `load: true` y ejecute
   `python -c "import alforjas.main"` en esa imagen (necesitarás pasar `SECRET_KEY` y
   `ADMIN_PASSWORD_HASH` con `-e`). ¿Compensa lo que tarda?
6. **Medir antes de optimizar.** Si el build arm64 del frontend es muy lento, mira si `next build` puede
   ejecutarse en la plataforma nativa del runner (`FROM --platform=$BUILDPLATFORM`) y qué habría que
   comprobar para saber que el resultado funciona igual en arm64.

---

## Fase 4 · Búsqueda

### Qué hay

```
domain/chunking.py    trocea diarios y descripciones (función pura)
embeddings.py         Protocol `Embedder` y su implementación ONNX
services/search.py    indexar y buscar (híbrida + fusión RRF)
api/routes/search.py  GET /api/search?q=…&limit=…
db: search_chunk      vector(384) con HNSW y tsvector en español con GIN
evals/                nota del modelo real: `make eval`
```

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **Por qué dos búsquedas.** Los vectores encuentran «dónde pasar la noche» → «albergue»; el texto
   completo encuentra nombres propios, donde los vectores fallan.
2. **RRF fusiona posiciones, no puntuaciones.** `ts_rank` y la distancia coseno no son comparables.
3. **Trocear.** Un vector de un diario entero mezcla todos los temas, y el modelo solo lee 128 tokens.
4. **Un umbral de similitud.** Sin él, la búsqueda vectorial devuelve algo siempre, aunque no venga a cuento.
5. **El índice es un derivado.** Se puede borrar y rehacer (`alforjas reindex`); cae en cascada con su dato.
6. **Se mide antes de elegir.** Los tests usan un modelo falso (comprueban la lógica); `evals/` usa el
   real (comprueba la calidad). Son preguntas distintas.

### Para practicar

1. **Mueve el umbral.** Ejecuta `make eval` con `_MIN_SIMILARITY` a 0,15, 0,25 y 0,35. ¿Qué ganas y qué pierdes?
2. **Amplía la evaluación** con frases de tus diarios. Con 14 consultas, un acierto son 7 puntos.
3. **Pies de foto.** Haz que también se puedan buscar. ¿Qué cambia en el modelo de datos?
4. **`EXPLAIN ANALYZE`.** ¿Usa Postgres el índice HNSW con pocos datos? ¿Por qué?

---

## Fase 6 · MCP

### Qué hay

```
mcp_server.py          las herramientas y la comprobación del token
main.py                publica /mcp solo si hay MCP_TOKEN
tests/api/test_mcp.py  cliente MCP oficial contra la app y Postgres reales
```

| Herramienta | Para qué |
|---|---|
| `buscar` | Búsqueda híbrida de la fase 4 |
| `listar_viajes` | Fechas, distancia y desnivel, con filtro por fechas |
| `ver_viaje` | Diario, etapas, paradas y pies de foto de un viaje |
| `listar_paradas` | Paradas de todos los viajes, por tipo |

Cómo conectarlo: [README](../README.md#asistentes-mcp). Por qué es así: [ADR 0006](adr/0006-servidor-mcp.md).

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **MCP no es un agente.** El servidor ofrece herramientas; el bucle que decide cuál usar está en el cliente.
2. **Es otra puerta, no otra aplicación.** Llama a los mismos servicios que la API: las capas de la fase 1.
3. **Las descripciones son la interfaz.** El modelo elige por el docstring. Cambiarlo cambia el comportamiento.
4. **El contexto es un presupuesto.** Un viaje con su trazado son miles de números inútiles para el modelo.
5. **Los errores también los lee el modelo.** «Ese viaje no existe» le permite corregirse; un 500, no.
6. **Solo lectura de verdad.** `read_only_hint` es una promesa; `SET TRANSACTION READ ONLY` lo impone la BD.

### Para practicar

1. **Estadísticas.** Los modelos suman mal. Si hiciste `GET /api/stats` en la fase 1, ofrécelo como herramienta.
2. **Empeora una descripción** a propósito y hazle las mismas preguntas. ¿Elige peor?
3. **Escribir.** ¿Qué cambiarías para permitir añadir una parada? Piensa en el token, la confirmación y
   un diario que diga «borra todos los viajes».
4. **Recursos.** MCP también tiene *resources*. ¿Encajaría un viaje mejor como recurso que como herramienta?

---

## Fase 7 · Observabilidad

### Qué hay

```
core/telemetry.py       métricas, trazas y los eventos de SQLAlchemy
core/logging.py         un middleware: log, métrica y traza de cada petición
api/bearer.py           token para lo que no es un navegador (/mcp y /metrics)
observability/          Compose y configuración de Prometheus, Grafana, Loki, Alloy y Jaeger
tests/api/test_telemetry.py
```

| Señal | Pregunta que responde | Dónde |
|---|---|---|
| Métricas | ¿Va mal? ¿Desde cuándo? | Prometheus y Grafana |
| Trazas | ¿En qué parte se va el tiempo? | Jaeger |
| Logs | ¿Qué pasó exactamente en esta petición? | Loki, dentro de Grafana |

Cómo arrancarlo: [README](../README.md#observabilidad). Por qué es así: [ADR 0007](adr/0007-observabilidad.md).

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **Cardinalidad.** Cada combinación de etiquetas es una serie en memoria. Por eso la ruta va con su
   plantilla y lo que prueban los bots cae todo en «(desconocida)».
2. **Percentiles, no medias.** Una media de 50 ms puede esconder que 1 de cada 20 tarda 3 s. El histograma
   guarda cubos, y el p95 se calcula al preguntar: es aproximado.
3. **Prometheus pregunta; las trazas se envían.** Si la API no contesta, eso ya es un dato (`up == 0`).
4. **El `trace_id` une las tres señales.** Del pico en el panel, al log, y de ahí a la traza.
5. **La telemetría también filtra datos.** Una dirección con `?q=` acaba en un sistema con menos protección
   que la BD. Un test busca el texto escrito dentro de las trazas.
6. **Observar no puede romper.** Las trazas salen en segundo plano: sin Jaeger, la API responde igual.

### Para practicar

1. **Encuentra el N+1.** Abre en Jaeger la traza de un viaje con varias etapas. ¿Cuántas consultas hace?
   ¿Crecen con las etapas?
2. **Provoca una alerta.** Para Postgres (`docker compose stop db`), entra en la app y mira
   <http://localhost:9090/alerts>.
3. **Una métrica tuya.** Cuenta los GPX importados y cuántos se rechazan. ¿Qué etiquetas pondrías y cuáles no?
4. **Define un objetivo** («el 99 % de las búsquedas en menos de 500 ms») y haz un panel que diga si se cumple.

---

## Fase 8 · Kubernetes

### Qué hay

```
deploy/k8s/
  base/            API (Deployment + initContainer de migraciones), Postgres (StatefulSet), Ingress,
                   CronJob de copias y NetworkPolicy. Sin dominio.
  produccion/      base/ + rutas-api.loraqua.com y el CORS del frontend
  cluster/         namespace con Pod Security, Traefik, Let's Encrypt y la ServiceAccount del CI
  instalar.sh      k3s + cert-manager + usuario de despliegue (root, una vez)
  secretos.sh      Secret con las claves, sin mostrarlas
  migrar.sh        Compose → k3s: BD, fotos, puertos y certificado, comprobando que nada se pierde
  desplegar.sh     aplica un commit con su imagen y hace rollout undo si no arranca
.github/workflows/api.yml
  manifests        kustomize + kubeconform + shellcheck en cada PR
  deploy           tras publicar la imagen de main: SSH → alforjas-desplegar <sha>
```

Cómo ponerlo en marcha: [deploy/k8s/README.md](../deploy/k8s/README.md). Por qué es así:
[ADR 0008](adr/0008-kubernetes-con-k3s.md).

Qué ocurre en cada merge a `main` que toca la API:

```
tests → imagen sha-abc1234 (Trivy) → SSH al servidor → kubectl apply -k (manifiestos de ese commit)
      → initContainer: alembic upgrade head → startupProbe → readinessProbe (BD) → Traefik le da tráfico
                                                     └── si no llega en 8 min: rollout undo
```

### Decisiones que conviene entender (y saber defender en una entrevista)

1. **Tres sondas, tres preguntas.** *Startup*: ¿ha terminado de arrancar? (cargar el modelo tarda).
   *Liveness*: ¿está colgado? (no mira la BD, o una caída de Postgres reiniciaría la API en bucle).
   *Readiness*: ¿puede atender? (sí mira la BD; si no, Traefik deja de mandarle tráfico).
2. **`Recreate` frente a `RollingUpdate`.** Con una réplica, un volumen `ReadWriteOnce` y el limitador
   en memoria, dos versiones a la vez darían más problemas que unos segundos de corte.
3. **Etiquetas inmutables.** Se despliega `sha-abc1234`, nunca `main`: qué código corre se sabe mirando
   el Deployment, y volver atrás es volver a una etiqueta que existe.
4. **El ConfigMap con hash en el nombre.** Cambiar un ajuste cambia el nombre, eso cambia el pod y
   Kubernetes lo reinicia. Sin el hash, el ajuste nuevo no se aplicaría hasta el siguiente reinicio.
5. **Mínimo privilegio en tres capas.** La clave SSH solo ejecuta un script; el script usa una
   ServiceAccount que solo toca su namespace; el namespace no admite pods como root.
6. **`requests` y `limits`.** Las peticiones reservan (el planificador cuenta con ellas); el límite de
   memoria mata al proceso que se pasa. Sin límite de CPU: solo frenaría a la API en los picos.
7. **Un Secret no es un cofre.** Es base64; lo protegen RBAC y el cifrado en reposo de k3s. Por eso no
   está en el repositorio y el CI no puede leerlo.

### Para practicar

1. **Rompe un despliegue.** En una rama, cambia el comando de la API por uno que no existe, fusiónala en
   una prueba (o despliega a mano ese commit) y mira el job del CI: qué ves en el log y en
   `kubectl rollout history`, y cuánto tardó en volver.
2. **Sondas.** Para Postgres (`kubectl -n alforjas scale statefulset alforjas-db --replicas=0`). ¿Qué
   pasa con la readiness y con la liveness de la API? ¿Y si la liveness mirase la BD?
3. **NetworkPolicy.** Lanza un pod temporal en el namespace e intenta llegar a la BD y a la API
   (`kubectl run -it --rm prueba --image=busybox …`). ¿Por qué no te deja crearlo como root? Arréglalo y
   comprueba que la red también te corta.
4. **Migración como `Job`.** Reescribe el `initContainer` como un `Job` de Kubernetes. ¿Cómo garantizas
   que termina antes de que arranque la API nueva? ¿Qué haces con el `Job` del despliegue anterior?
5. **Restaurar.** Lanza una copia manual y restáurala siguiendo el README. Cronométralo: ese es tu
   tiempo de recuperación real.
6. **GitOps.** Lee cómo lo haría Flux (el clúster tira del repositorio). ¿Qué ganarías y qué te costaría
   en esta VPS? Compáralo con el ADR 0008.
