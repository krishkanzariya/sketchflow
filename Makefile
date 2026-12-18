# Convenience commands. The backend venv and web dependencies must exist first;
# see README.md for one-time setup.

PYTHON := services/api/.venv/bin/python

.PHONY: help install api web test backend-test web-test build clean

help:
	@echo "make install       install backend + frontend dependencies"
	@echo "make api           run FastAPI on http://127.0.0.1:8000"
	@echo "make web           run the Vite dev server on http://localhost:5173"
	@echo "make test          run backend and frontend tests"
	@echo "make build         production build of apps/web"
	@echo "make clean         remove caches and the web build"

install:
	cd services/api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd apps/web && npm install

api:
	cd services/api && .venv/bin/uvicorn main:app --reload --port 8000

web:
	cd apps/web && npm run dev

test: backend-test web-test

backend-test:
	cd services/api && .venv/bin/python -m pytest

web-test:
	cd apps/web && npm test && npm run build

build:
	cd apps/web && npm run build

clean:
	rm -rf apps/web/dist apps/web/node_modules/.vite
	find services/api -type d -name __pycache__ -prune -exec rm -rf {} +
