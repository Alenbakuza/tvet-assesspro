# AssessPro local development. Needs Python 3.13 with uv, Node 22 with pnpm, and Postgres 16
# (run `make db` for a Docker one, or use your own on localhost:5432 with user/password postgres).
.PHONY: setup db migrate seed api simulate web test test-backend test-web typecheck build

setup:
	cd backend && uv sync
	cd web && pnpm install

db:
	docker compose up -d db

migrate:
	cd backend && .venv/bin/alembic upgrade head

seed: migrate
	cd backend && .venv/bin/python -m assess.tools.seed --reset

api:
	cd backend && .venv/bin/uvicorn assess.main:app --port 8000 --reload --reload-dir src

# Makes the live Maths session look like a busy computer lab: candidates answer, drop off and come back.
simulate:
	cd backend && .venv/bin/python -m assess.tools.simulate_lab --api http://localhost:8000 --minutes 30

web:
	cd web && pnpm dev

test: test-backend test-web

test-backend:
	cd backend && .venv/bin/pytest -q

test-web:
	cd web && pnpm -r run test

typecheck:
	cd web && pnpm -r run typecheck

build:
	cd web && pnpm -r --filter "./apps/*" run build
