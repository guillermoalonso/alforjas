# 0004 · CI/CD con GitHub Actions, imágenes multi-arquitectura en GHCR y Trivy

- Estado: aceptada
- Fecha: 2026-12-15

## Contexto

El repositorio contiene la API y el frontend (`alforjas-api/`, `alforjas-web/`). Queremos que cada
cambio pase las mismas comprobaciones que `make check` sin depender de que alguien se acuerde, y que
las imágenes se construyan para amd64 **y arm64** (la Raspberry Pi) y se publiquen sin coste.

## Decisión

1. **Un workflow por componente** (`api.yml`, `web.yml`) con filtro de rutas, y **uno reutilizable**
   (`_docker.yml`) para construir, escanear y publicar. Así la lógica de Docker vive en un único sitio.
2. **El CI ejecuta los mismos comandos que local**: `make lint`, `make types`, `make test`
   (el Makefile es la fuente de verdad), `npm ci` + `npm run build` en el frontend. Con `UV_LOCKED=1`
   falla si `uv.lock` no coincide con `pyproject.toml`.
3. **Postgres real como servicio** (`pgvector/pgvector:pg17`, la misma imagen que Compose) y
   `alembic check`: falla si un modelo cambió sin su migración.
4. **Orden de la imagen: construir amd64 → escanear con Trivy → publicar amd64+arm64.** Trivy bloquea
   con vulnerabilidades `CRITICAL`/`HIGH` que ya tengan parche (`ignore-unfixed`). En PRs solo se
   construye y se escanea; se publica en `push` a `main` y en etiquetas `v*`.
5. **arm64 con QEMU** en el runner estándar, no con runners ARM nativos.
6. **GHCR con el `GITHUB_TOKEN`** del job (sin secretos que crear ni rotar) y permisos mínimos:
   el token es de solo lectura por defecto y solo el job de imágenes recibe `packages: write`.
7. **Actions fijadas por SHA de commit** (con la versión en un comentario) y Dependabot para
   actualizarlas junto con las dependencias de Python, npm y las imágenes base.
8. **Configuración del frontend en el build**: `NEXT_PUBLIC_*` se pasan como *build args* desde
   variables del repositorio (no son secretos).

## Consecuencias

- **Coste cero.** Los runners estándar son gratuitos (con cuota mensual en repositorios privados,
  ilimitados en públicos). Lo que más minutos gasta es compilar arm64 emulado: por eso solo ocurre al
  publicar y se reutiliza la caché de capas. Si el repositorio fuera público, los runners
  `ubuntu-24.04-arm` serían gratuitos y mucho más rápidos: se cambiaría QEMU por una matriz nativa.
- **Una etiqueta `v*` ignora el filtro de rutas** y publica API y frontend a la vez, con la misma versión.
- **Trampa con los filtros de rutas**: si en la protección de rama marcas como obligatorio un check de
  un workflow filtrado, un PR que no toque esas rutas se queda esperando para siempre. Hoy no hay
  protección; si se añade, hay que sustituir el filtro por un job que decida si hay trabajo.
- **Trivy escanea solo amd64.** El sistema base y las dependencias son los mismos en arm64, así que el
  riesgo es bajo, pero no es una garantía. Un CVE nuevo en la imagen base puede poner `main` en rojo
  sin que haya cambiado el código: es el comportamiento buscado, y la solución es actualizar la base.
- **Por qué SHA y no `@v4`:** una etiqueta se puede mover. Aqua Security publicó en las notas de
  `trivy-action` que respondía a un ataque a la cadena de suministro (marzo de 2026) y que había
  rehecho sus etiquetas: justo la Action de seguridad era el vector. Con el SHA, el código que se
  ejecuta es el que revisaste; Dependabot propone cada subida como un PR visible.
- **La imagen web queda atada a un dominio** porque Next.js incrusta `NEXT_PUBLIC_*` al compilar. Vale
  para una sola persona con un solo dominio. Al llegar a Kubernetes (fase 8) se revisará si compensa
  leer la configuración en tiempo de ejecución para tener una única imagen.
- **La base oficial no siempre trae los últimos parches.** La imagen de la API ejecuta `apt-get upgrade`
  (con la fecha como *build arg* para que la caché no lo congele) y las imágenes finales no incluyen
  `pip` ni `npm`. A cambio, dos builds del mismo commit en días distintos pueden no ser idénticos.
- Sin despliegue automático todavía: la fase 8 añadirá el paso que actualiza el clúster desde CI.
