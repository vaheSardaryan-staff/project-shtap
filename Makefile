PY ?= .venv/bin/python
NPM ?= npm --prefix frontend

.PHONY: install install-ml install-e2e run dev frontend test test-frontend lint typecheck coverage evaluate e2e load-test check check-all docker compose deploy clean

install:            ## Python venv + frontend packages
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
	$(NPM) ci

install-ml:         ## HuggingFace backend (PyTorch + ~470 MB model on first use)
	.venv/bin/pip install -r requirements-ml.txt

run: frontend       ## Production-like: FastAPI serves the built React app on :8000
	$(PY) -m uvicorn app.main:app --port 8000

dev:                ## Hot reload: API on :8000 + Vite on :5173 (open :5173)
	$(PY) -m uvicorn app.main:app --reload --port 8000 & $(NPM) run dev; kill %1

frontend:
	$(NPM) run build

test:
	$(PY) -m pytest

test-frontend:
	$(NPM) test

lint:
	$(PY) -m ruff check app scripts tests
	$(NPM) run lint

typecheck:
	$(PY) -m mypy
	$(NPM) run typecheck

coverage:
	$(PY) -m pytest --cov --cov-report=term-missing

evaluate:           ## Writes docs/evaluation.md (dev + held-out corpora, baseline)
	$(PY) -m scripts.evaluate --out docs/evaluation.md

install-e2e:        ## Playwright + headless Chromium for browser tests
	.venv/bin/pip install playwright && $(PY) -m playwright install chromium

e2e: frontend       ## 96 browser tests on their own server (E2E_BASE_URL=... targets another stack)
	$(PY) -m pytest -m e2e tests/e2e

load-test:          ## 550 concurrent requests + 10 live dashboards on a throw-away server
	$(PY) -m scripts.load_test

check: lint typecheck coverage test-frontend   ## Fast checks (the CI backend and frontend jobs)

check-all: check e2e load-test   ## Everything, including browser and load tests

docker:
	docker build -t shtap . && docker run --rm -p 8000:8000 shtap

compose:            ## API + PostgreSQL
	docker compose up --build

deploy:             ## Build and run on the server (default: ssh alias "ovh", https://shtap.doq.am)
	deploy/ovh/deploy.sh

clean:
	rm -rf frontend/dist .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage triage.db triage.db-*
