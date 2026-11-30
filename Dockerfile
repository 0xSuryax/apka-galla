# syntax=docker/dockerfile:1
# Aapka Galla: one image that builds the React UI and serves it from the FastAPI backend.

# ---- 1. build the frontend -------------------------------------------------------------
FROM node:24-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. runtime: Python backend serving the built UI -----------------------------------
FROM python:3.14-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    GALLA_DB=/app/backend/data/galla.sqlite
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/app ./app
COPY backend/samples ./samples
COPY backend/evals ./evals
COPY --from=web /app/frontend/dist /app/frontend/dist
RUN useradd --create-home --uid 10001 galla && mkdir -p /app/backend/data && chown -R galla /app/backend/data
USER galla
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/state' % os.environ.get('PORT','8000'), timeout=2).status == 200 else 1)"
# PORT is set by hosts like Render; defaults to 8000 for docker compose
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
