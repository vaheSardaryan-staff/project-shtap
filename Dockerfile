# ---- stage 1: build the React frontend ---------------------------------------
FROM node:24-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- stage 2: Python runtime ---------------------------------------------------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    TRIAGE_FRONTEND_DIST=/srv/frontend/dist
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt asyncpg

COPY app ./app
COPY scripts ./scripts
COPY --from=frontend /web/dist ./frontend/dist

RUN useradd --create-home triage && mkdir -p /srv/data && chown -R triage /srv
USER triage
ENV TRIAGE_DATABASE_URL=sqlite+aiosqlite:////srv/data/triage.db

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
