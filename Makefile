PY ?= .venv/bin/python

.PHONY: install run test coverage evaluate docker

install:
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest

coverage:
	$(PY) -m pytest --cov=app --cov-report=term-missing

evaluate:
	$(PY) -m scripts.evaluate --out docs/evaluation.md

docker:
	docker build -t medical-triage . && docker run --rm -p 8000:8000 medical-triage
