# syntax=docker/dockerfile:1.7

# ---------------------------------------------------------------------------
# 1. Vue UI (Vite -> calls_web/static/build)
# ---------------------------------------------------------------------------
FROM node:24-bookworm-slim AS ui

WORKDIR /src/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# vite.config.js writes to ../calls_web/static/build
RUN npm run build

# ---------------------------------------------------------------------------
# 2. Python dependencies (venv is copied into the runtime image)
# ---------------------------------------------------------------------------
FROM python:3.13-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------------------------------------------------------------------------
# 3. Runtime
# ---------------------------------------------------------------------------
FROM python:3.13-slim-bookworm AS runtime

ARG APP_VERSION=dev
ARG GIT_REVISION=unknown

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/app/whisper-cache \
    TZ=Europe/Moscow \
    LANG=C.UTF-8 \
    APP_PORT=8000

# ffmpeg  — pydub/ffmpeg decoding
# libpq5  — psycopg2 runtime
# libgomp1 — CTranslate2 / onnxruntime OpenMP runtime
# tzdata  — naive datetime.now() must follow TZ
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ffmpeg \
        libpq5 \
        libgomp1 \
        tzdata \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

COPY main.py alembic.ini calls_alembic.ini ./
COPY classes ./classes
COPY calls_web ./calls_web
COPY data ./data
COPY database ./database
COPY dependencies ./dependencies
COPY entities ./entities
COPY middleware ./middleware
COPY models ./models
COPY routes ./routes
COPY threads ./threads
COPY --from=ui /src/calls_web/static/build ./calls_web/static/build

RUN useradd -m -u 1000 calls \
    && mkdir -p /app/whisper-cache /app/logs /app/tmp \
    && chown -R calls:calls /app

USER calls

LABEL org.opencontainers.image.title="speech-analyzer" \
      org.opencontainers.image.description="Speech recognition and call analysis service with Vue UI" \
      org.opencontainers.image.version="$APP_VERSION" \
      org.opencontainers.image.revision="$GIT_REVISION"

# Информационно: фактический порт прослушивания задаётся APP_PORT (по умолчанию 8000).
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('APP_PORT', '8000'))"

CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${APP_PORT:-8000}"]
