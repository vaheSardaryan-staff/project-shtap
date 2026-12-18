PY ?= .venv/bin/python
NPM ?= npm --prefix frontend

.PHONY: install install-ml install-e2e run dev frontend test test-frontend lint typecheck coverage evaluate benchmark repvig-fetch repvig spelling-protected external-check tune clinician-sheets clinician-score snomed-check e2e load-test screenshots check check-all docker docker-hf compose deploy clean

install:            ## Python venv + frontend packages
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt -c constraints.txt
	$(NPM) ci

install-ml:         ## HuggingFace backend: ONNX Runtime, no PyTorch (118 MB int8 model on first use)
	.venv/bin/pip install -r requirements-ml.txt -c constraints.txt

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

evaluate:           ## Writes docs/evaluation.md (dev + held-out corpora, baseline) and docs/external-benchmark.md
	$(PY) -m scripts.evaluate --out docs/evaluation.md
	$(PY) -m scripts.external_benchmark --out docs/external-benchmark.md

benchmark:          ## Writes docs/external-benchmark.md (45 published vignettes vs 22 apps and 91 laypeople)
	$(PY) -m scripts.external_benchmark --out docs/external-benchmark.md

repvig-fetch:       ## Downloads the 44 RepVig posts (Internet Archive, June 2023) into data/repvig/ (git-ignored), hash-checked
	$(PY) -m scripts.repvig fetch

repvig:             ## Writes docs/repvig-benchmark.md (real patients' posts, physicians' levels; needs repvig-fetch)
	$(PY) -m scripts.repvig run --not-blind --out docs/repvig-benchmark.md

spelling-protected: ## Regenerates the real English words the typo layer must not correct (needs /usr/share/dict/words)
	$(PY) -m scripts.spelling_protected

external-check:     ## Re-downloads the benchmark's public sources and checks the data file against them (network)
	$(PY) -m scripts.external_sources

tune:               ## Writes docs/tuning.md (semantic thresholds, development data only)
	$(PY) -m scripts.tune --out docs/tuning.md

clinician-sheets:   ## Writes docs/clinician-review/: blind rating sheets (en/ru/hy), CSV templates, code key
	$(PY) -m scripts.clinician_review sheets

# LANG is also the shell's locale, so only hy/ru/en count as a choice; anything else (en_US.UTF-8) means en.
clinician-score:    ## Scores physician ratings: make clinician-score RATINGS=path.csv [LANG=hy] (RATINGS="a.csv b.csv" for two)
	@test -n "$(RATINGS)" || { echo "usage: make clinician-score RATINGS=path.csv [LANG=hy|ru|en]" >&2; exit 2; }
	PYTHONUTF8=1 $(PY) -m scripts.clinician_review score $(RATINGS) --lang $(if $(filter hy ru en,$(LANG)),$(LANG),en)

snomed-check:       ## Verifies the SNOMED CT subset and hierarchy against the International Edition (network)
	$(PY) -m scripts.snomed_sync --check

install-e2e:        ## Playwright + headless Chromium for browser tests
	.venv/bin/pip install playwright -c constraints.txt && $(PY) -m playwright install chromium

e2e: frontend       ## 106 browser tests on their own server (E2E_BASE_URL=... targets another stack)
	$(PY) -m pytest -m e2e tests/e2e

load-test:          ## 550 concurrent requests + 10 live dashboards on a throw-away server
	$(PY) -m scripts.load_test

screenshots: frontend  ## Re-capture docs/screenshots/*.png in a real browser (throw-away server, demo data only)
	$(PY) -m scripts.screenshots

check: lint typecheck coverage test-frontend   ## Fast checks (the CI backend and frontend jobs)

check-all: check e2e load-test   ## Everything, including browser and load tests

docker:
	docker build -t shtap . && docker run --rm -p 8000:8000 shtap

docker-hf:          ## Same image with the HuggingFace MiniLM (int8 ONNX) baked in as the semantic backend
	docker build --build-arg SEMANTIC_BACKEND=transformer -t shtap-hf . && docker run --rm -p 8000:8000 shtap-hf

compose:            ## API + PostgreSQL
	docker compose up --build

deploy:             ## Build and run on the server (default: ssh alias "ovh", https://shtap.doq.am)
	deploy/ovh/deploy.sh

clean:
	rm -rf frontend/dist .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage triage.db triage.db-*
