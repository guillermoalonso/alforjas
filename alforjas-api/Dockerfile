# syntax=docker/dockerfile:1
# ── Etapa 1: instalar dependencias con uv (rápido y reproducible gracias a uv.lock) ──
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Primero solo las dependencias: esta capa se cachea mientras no cambie uv.lock.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-dev --no-install-project

COPY pyproject.toml uv.lock README.md alembic.ini ./
COPY src ./src
COPY migrations ./migrations
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

# ── Modelo de embeddings ─────────────────────────────────────────────────────
# Va dentro de la imagen (~125 MB): arranca sin red y es siempre el mismo. $BUILDPLATFORM porque los
# ficheros no dependen de la arquitectura y así no se descargan bajo emulación.
FROM --platform=$BUILDPLATFORM python:3.13-slim AS model
COPY scripts/download_model.py /tmp/
RUN python /tmp/download_model.py /models

# ── Etapa 2: imagen final mínima, sin uv ni compiladores ─────────────────────
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" DATA_DIR=/data
WORKDIR /app
# La imagen base puede ir por detrás de los parches de Debian, así que se aplican aquí. pip no se usa
# en ejecución (la app va en /app/.venv) y arrastra librerías con avisos, así que se quita.
# APT_SNAPSHOT cambia cada día en CI para que la caché de capas no congele paquetes antiguos.
ARG APT_SNAPSHOT=""
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
    && /usr/local/bin/python -m pip uninstall -y pip
RUN useradd --uid 1000 --create-home app && mkdir -p /data && chown app:app /data
COPY --from=model /models /app/models
COPY --from=build --chown=app:app /app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1
# Un único worker: el limitador de intentos vive en memoria (ver docs/adr/0002).
CMD ["uvicorn", "alforjas.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
