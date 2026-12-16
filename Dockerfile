# ---- stage 1: build the React frontend ---------------------------------------
FROM node:24-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- stage 2: Python runtime ---------------------------------------------------
FROM python:3.13-slim
# Semantic fallback: charngram (default, no model) or transformer, which bakes the HuggingFace MiniLM
# int8 ONNX model (118 MB, ONNX Runtime, no PyTorch) into the image:
#   docker build --build-arg SEMANTIC_BACKEND=transformer -t shtap-hf .
ARG SEMANTIC_BACKEND=charngram
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    TRIAGE_FRONTEND_DIST=/srv/frontend/dist \
    TRIAGE_SEMANTIC_BACKEND=${SEMANTIC_BACKEND} \
    TRIAGE_TRANSFORMER_DIR=/srv/models/minilm
WORKDIR /srv

# constraints.txt pins every package (asyncpg included) to the tested versions, so a rebuild cannot pick up new releases.
COPY requirements.txt requirements-ml.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt asyncpg \
 && if [ "$SEMANTIC_BACKEND" = "transformer" ]; then pip install --no-cache-dir -r requirements-ml.txt -c constraints.txt; fi

COPY app ./app
COPY scripts ./scripts
RUN if [ "$SEMANTIC_BACKEND" = "transformer" ]; then \
      HF_HOME=/tmp/hf python -c "from app.nlp.semantic import TransformerBackend as T; T.download('/srv/models/minilm')" \
      && rm -rf /tmp/hf; \
    fi
COPY --from=frontend /web/dist ./frontend/dist

RUN useradd --create-home triage && mkdir -p /srv/data && chown -R triage /srv
USER triage
ENV TRIAGE_DATABASE_URL=sqlite+aiosqlite:////srv/data/triage.db

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
