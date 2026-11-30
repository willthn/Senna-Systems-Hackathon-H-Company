# Senna on Railway: the FastAPI back and the built React cockpit in ONE image, one service, one address.
# Build from the repo root (Railway: root directory = repo root, builder = Dockerfile).
#
# ONE REPLICA ONLY: the incident state (calls, actions, chronology) lives in the process memory.
# Two replicas would each hold a different state; keep numReplicas = 1 (railway.json) and one uvicorn worker.

# ---- stage 1: the cockpit (same-origin build: the API and the WebSocket are the page's own origin)
FROM node:22-slim AS cockpit
WORKDIR /repo
# the cockpit imports the shared contract (@contrat -> ../contrat)
COPY front/package.json front/package-lock.json front/
RUN cd front && npm ci --no-audit --no-fund
COPY contrat contrat
COPY front front
ENV VITE_BACK_URL=same-origin \
    VITE_MODE=real
RUN cd front && npm run build

# ---- stage 2: the back, with the built cockpit
FROM python:3.12-slim AS app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PORT=8000 \
    FRONT_DIST=/app/front/dist
RUN pip install --no-cache-dir uv==0.12.21

# Dependencies first (cached until pyproject.toml / uv.lock change)
WORKDIR /app
COPY back/pyproject.toml back/uv.lock back/
RUN cd back && uv sync --frozen --no-dev --no-install-project

# The layout the back expects under REPO_ROOT (/app): contrat/, procedures/, audio/ (mp3 + script.json + gladia.json), back/
COPY contrat contrat
COPY procedures procedures
COPY audio audio
COPY back/app back/app
COPY --from=cockpit /repo/front/dist front/dist

RUN useradd --system --uid 10001 --no-create-home senna
USER senna

WORKDIR /app/back
EXPOSE 8000
# Railway injects $PORT. One process, one worker (see above).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
