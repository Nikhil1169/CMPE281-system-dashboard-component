# SafeNest System Dashboard (F1): one-command targets.
.PHONY: help install demo up down seed dev dev-backend dev-frontend test test-backend test-frontend test-e2e alert offline scenario simulate logs screenshots sounds

STUBS_URL ?= http://localhost:9000
help:
	@echo "make install    install backend (uv) and frontend (pnpm) dependencies"
	@echo "make demo       docker compose up (postgres, redis, stubs, dashboard, web) + seed data -> http://localhost:8080"
	@echo "make dev        no Docker: dashboard with in-process stubs, SQLite, in-memory Redis (:8000) + Vite (:5173)"
	@echo "make test       pytest + Vitest + Playwright e2e, with a summary and coverage"
	@echo "make scenario   live demo: a cough, then glass breaks in the Lopez kitchen (H-1042)"
	@echo "make alert      one emergency alert   make offline   one device goes offline (15 min ago)"
	@echo "make simulate   random alerts and device changes, ~6 per minute"
	@echo "make record     record the live-alert moment to screenshots/video/live-alert.webm"
	@echo "make sounds     listen to every alert sound clip with its label (TYPES=\"fall cough\" for some)"

sounds:
	@python3 scripts/play_sounds.py $(TYPES)

install:
	cd backend && uv sync
	cd frontend && pnpm install && npx playwright install chromium

# ---------- Docker (paper deployment: one image per service) ----------
demo: up seed
	@echo ""
	@echo "SafeNest is running:  http://localhost:8080   (API docs http://localhost:8000/docs)"
	@echo "Log in with maria@example.com / staff@safenest.io / dev@safenest.io, password SafeNest2026!"
	@echo "Live demo:  make scenario   (or make simulate)"

up:
	docker compose up -d --build
	@echo "waiting for the dashboard..."; for i in $$(seq 1 60); do curl -sf http://localhost:8000/api/v1/health >/dev/null && break; sleep 2; done

seed:
	docker compose exec -T stubs python -m stubs.seed --reset
	docker compose exec -T redis redis-cli FLUSHALL
	docker compose restart dashboard
	@for i in $$(seq 1 30); do curl -sf http://localhost:8000/api/v1/health >/dev/null && break; sleep 1; done

down:
	docker compose down

logs:
	docker compose logs -f dashboard stubs

# ---------- without Docker ----------
dev:
	@echo "dashboard + stubs on :8000, web on :5173 (Ctrl+C stops both)"
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	cd backend && uv run uvicorn app.main:app --port 8000 --reload

dev-frontend:
	cd frontend && pnpm dev

# ---------- tests (component unit demo) ----------
test:
	@bash scripts/test_all.sh

test-backend:
	cd backend && uv run pytest -v --cov=app --cov=stubs

test-frontend:
	cd frontend && npx vitest run --coverage

test-e2e:
	cd frontend && npx playwright test

# ---------- live demo helpers (STUBS_URL=http://localhost:8000/stubs for make dev) ----------
scenario:
	cd backend && STUBS_URL=$(STUBS_URL) uv run python -m scripts.simulate scenario

alert:
	cd backend && STUBS_URL=$(STUBS_URL) uv run python -m scripts.simulate alert --house H-1042 --room Kitchen --type glass_break

offline:
	cd backend && STUBS_URL=$(STUBS_URL) uv run python -m scripts.simulate device --house H-1002 --state offline --minutes-ago 15

simulate:
	cd backend && STUBS_URL=$(STUBS_URL) uv run python -m scripts.simulate run --rate 6

record:
	cd frontend && WEB=$${WEB:-http://localhost:8080} STUBS_URL=$(STUBS_URL) node scripts/record_live_alert.mjs
