# SafeNest platform (F1 dashboard + F2 device manager + F3 alert monitor + F4 data management): one-command targets.
.PHONY: help install demo up down seed dev dev-backend dev-frontend test audit test-backend test-frontend test-e2e test-f2 test-f3 test-f4 alert offline online scenario simulate logs screenshots

STUBS_URL ?= http://localhost:9000
# In Docker the simulator sends sound events to the real alert monitor; with make dev (other STUBS_URL) it uses the stub
F3_URL ?= $(if $(filter http://localhost:9000,$(STUBS_URL)),http://localhost:8003,)
# ... and device changes go to the real device manager (F2)
F2_URL ?= $(if $(filter http://localhost:9000,$(STUBS_URL)),http://localhost:8002/api/v1,)
JWT_SECRET ?= change-me-in-production
SIM = STUBS_URL=$(STUBS_URL) F3_URL=$(F3_URL) F2_URL=$(F2_URL) JWT_SECRET=$(JWT_SECRET)
help:
	@echo "make install    install backend (uv) and frontend (pnpm) dependencies"
	@echo "make demo       docker compose up (F1 dashboard+web, F2 :8002 + MQTT, F3 :8003, F4 :8004, databases) + seed data -> http://localhost:8080"
	@echo "make dev        no Docker: dashboard with in-process stubs, SQLite, in-memory Redis (:8000) + Vite (:5173)"
	@echo "make test       F1 pytest + Vitest + Playwright e2e, F3 pytest, F4 pytest (when the stack is up), one summary"
	@echo "make audit      browser audit of every role, page, width and scenario (~6 min, stack up), then reseeds"
	@echo "make scenario   live demo: a cough, then glass breaks in the Lopez kitchen (H-1042)"
	@echo "make alert      one emergency alert   make offline   one device goes offline (15 min ago)"
	@echo "make online     H-1002's offline devices report again"
	@echo "make simulate   random alerts and device changes, ~6 per minute"
	@echo "make record     record the live-alert moment to screenshots/video/live-alert.webm"

install:
	cd safenest-f1/backend && uv sync
	cd safenest-f1/frontend && pnpm install && npx playwright install chromium

# ---------- Docker (paper deployment: one image per service) ----------
demo: up seed
	@echo ""
	@echo "SafeNest is running:  http://localhost:8080   (API docs http://localhost:8000/docs)"
	@echo "Log in with maria@example.com / staff@safenest.io / dev@safenest.io, password SafeNest2026!"
	@echo "Live demo:  make scenario   (or make simulate)"

up:
	docker compose up -d --build
	@echo "waiting for the dashboard..."; for i in $$(seq 1 60); do curl -sf http://localhost:8000/api/v1/health >/dev/null && break; sleep 2; done
	@echo "waiting for F3 and F4..."; for i in $$(seq 1 60); do curl -sf http://localhost:8003/health >/dev/null && curl -sf http://localhost:8004/api/v1/health >/dev/null && break; sleep 2; done

seed:
	docker compose stop f2-sim f2    # F2 must not write its old device states over the new seed
	docker compose exec -T stubs python -m stubs.seed --reset
	docker compose exec -T redis redis-cli -n 0 FLUSHDB
	docker compose exec -T f3 python -c "from app.seed import reset_and_seed; reset_and_seed()"
	docker compose exec -T postgres psql -U safenest -d safenest -q -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/002_platform.sql 2>&1 | grep -v NOTICE || true
	docker compose exec -T postgres psql -U safenest -d safenest -q -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/003_devices.sql 2>&1 | grep -v NOTICE || true
	docker compose exec -T f4 python -m app.platform_seed /seed/platform_seed.json
	docker compose restart f2 dashboard f3 f2-sim
	@for i in $$(seq 1 30); do curl -sf http://localhost:8000/api/v1/health >/dev/null && break; sleep 1; done

down:
	docker compose down

logs:
	docker compose logs -f dashboard stubs f3 f4

# ---------- without Docker ----------
dev:
	@echo "dashboard + stubs on :8000, web on :5173 (Ctrl+C stops both)"
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	cd safenest-f1/backend && uv run uvicorn app.main:app --port 8000 --reload

dev-frontend:
	cd safenest-f1/frontend && pnpm dev

# ---------- tests (component unit demo) ----------
test:
	@bash scripts/test_all.sh

test-backend:
	cd safenest-f1/backend && uv run pytest -v --cov=app --cov=stubs

test-frontend:
	cd safenest-f1/frontend && npx vitest run --coverage

test-e2e:
	cd safenest-f1/frontend && npx playwright test

test-f2:
	cd safenest-f2 && uv run --no-project --python 3.12 --with-requirements requirements-dev.txt python -m pytest -v

test-f3:
	cd safenest-f3 && MODEL_ADAPTER=mock uv run --no-project --python 3.12 --with-requirements backend/requirements.txt python -m pytest tests -v -m "not ollama"

test-f4:   # needs the Docker stack (make demo)
	docker compose run --rm --no-deps -T -v "$(CURDIR)/safenest-f4/service:/app" f4 sh -c "pip install -q --root-user-action=ignore -r requirements-dev.txt && pytest -v"

# audit: the full UI audit through nginx (real F1 + F3 + F4): all roles at 1440/1280/390 px, light and dark, every
# scenario. It changes data, so it always reseeds afterwards; it fails if any check fails. Report: test-results/audit/
audit:   # needs the Docker stack (make demo)
	@mkdir -p test-results/audit; WEB=$${WEB:-http://localhost:8080} node scripts/audit/platform_audit.mjs; echo $$? > test-results/audit/status
	@$(MAKE) --no-print-directory seed >/dev/null
	@echo "audit: data reseeded"; exit $$(cat test-results/audit/status)

# ---------- live demo helpers (STUBS_URL=http://localhost:8000/stubs for make dev) ----------
scenario:
	cd safenest-f1/backend && $(SIM) uv run python -m scripts.simulate scenario

alert:
	cd safenest-f1/backend && $(SIM) uv run python -m scripts.simulate alert --house H-1042 --room Kitchen --type glass_break

offline:
	cd safenest-f1/backend && $(SIM) uv run python -m scripts.simulate device --house H-1002 --state offline --minutes-ago 15

online:
	cd safenest-f1/backend && $(SIM) uv run python -m scripts.simulate device --house H-1002 --state online

simulate:
	cd safenest-f1/backend && $(SIM) uv run python -m scripts.simulate run --rate 6

record:
	cd safenest-f1/frontend && WEB=$${WEB:-http://localhost:8080} $(SIM) node scripts/record_live_alert.mjs
