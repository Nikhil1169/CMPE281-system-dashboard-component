# SafeNest — System Dashboard (F1)

CMPE 281, Group I. This repo implements **one component** of SafeNest, the **System Dashboard (F1)**, following
*SafeNest Detailed Component Design*, Part II (the paper is shared with the team separately, not in this repo). It uses the paper's endpoint names,
JSON shapes, class names and decision tables. The other components (F2 device manager, F3 alert monitor, F4 data
management) belong to teammates. Here they are **small stubs behind the exact API contracts**, with seed data and a
simulator, so the dashboard runs on its own. Each stub can be swapped for the real service by changing one URL.

| | |
|---|---|
| Web client | React 19, TypeScript, Vite, Tailwind 4, shadcn-style components (Radix), Motion, Recharts, Leaflet + OpenStreetMap |
| Dashboard service | Python 3.11, FastAPI, Uvicorn, Pydantic, httpx with a circuit breaker, Redis 7 (cache, sessions, pub/sub), WebSocket, ReportLab |
| Neighbor stubs | FastAPI + SQLAlchemy on PostgreSQL 16 (SQLite when run without Docker) |
| Tests | pytest (+coverage), Vitest, Playwright |

## Run it

**One command (Docker):**
```bash
make demo          # postgres, redis, stubs, dashboard, web; seeds ~120 San Jose homes
open http://localhost:8080
make scenario      # live demo: a cough, then glass breaking in the Lopez kitchen
```

**Without Docker** (SQLite, in-memory Redis, stubs in the same process):
```bash
make install       # uv sync + pnpm install + Playwright browser
make dev           # API http://localhost:8000 (docs at /docs), web http://localhost:5173
STUBS_URL=http://localhost:8000/stubs make scenario
```

Accounts (password `SafeNest2026!`):

| E-mail | Role | Lands on (Decision Table 4) |
|---|---|---|
| maria@example.com | owner, 1 home (H-1042 Lopez home) | Owner home |
| james@example.com | owner, 2 homes | Own map |
| newowner@example.com | owner, 0 homes | Add home |
| dev@safenest.io | device team, 24 assigned homes | City map |
| staff@safenest.io | cloud service staff | Operations |

Simulator: `make alert` (one emergency), `make offline` (a device offline for 15 min, so the home turns yellow),
`make simulate` (random events, ~6 per minute), `make scenario` (the demo storyline).

## Tests (component unit demo)

```bash
make test
```
This runs 146 pytest tests: all five decision tables and the access matrix, the backend functions, an API contract
test for **every endpoint** in Tables 7–9 plus the addition, and WebSocket tests that assert a new alert arrives in
under 1 second. It then runs 13 Vitest component tests and the Playwright end-to-end main scenario, and prints one
summary with coverage. Backend coverage is about 92%. Frontend coverage is low (about 15%): the component tests cover
the shared logic, and the pages are covered by the end-to-end test instead. HTML reports are written to `test-results/`.

## Layout

```
safenest-f1/backend/   app/        dashboard service F1 (routers, services, rules, gateways, live, jobs, infra)
           stubs/      F2 / F3 / F4 stubs + seed.py
           scripts/    simulate.py
           tests/      unit/ contract/ live/
safenest-f1/frontend/  src/pages/  one file per screen   src/api/ ApiClient, LiveClient   src/store/ HouseStore, AuthStore
           src/components/  ui (shadcn-style), charts, motion, status, layout      e2e/  Playwright
docker-compose.yml  Makefile  DESIGN.md  TRACEABILITY.md  DEMO_SCRIPT.md   (safenest-f1/DEPLOY_EC2.md, PLAN.md)
```

## Documents
- **TRACEABILITY.md**: paper function F1.x → file → endpoint → test, plus every difference from the paper.
- **DEMO_SCRIPT.md**: the 6-minute click-by-click scenario.
- **safenest-f1/DEPLOY_EC2.md**: Docker on EC2, pointing at the real components, and the production shape on AWS.
- **DESIGN.md**: the visual system (adapted from the Vercel DESIGN.md, with Linear's surfaces for dark mode).

## Design and screenshots
- `DESIGN.md` and `PRODUCT.md` (written by Impeccable's init) describe the visual system and the product. Impeccable's design-detector hook is on for this project (`.impeccable/config.json`).
- `safenest-f1/screenshots/before` and `safenest-f1/screenshots/after` hold the design pass (critique, fix, screenshot again) for the map, the alerts list and the charts, at 1440 and 1280 px. They also have the login, dark-theme and phone (390 px) shots.
- `safenest-f1/screenshots/video/live-alert.mp4` records a new alert turning a pin red and updating the list live.

## Pointing at the real components
Set `F2_URL`, `F3_URL`, `F4_URL` (and a shared `REDIS_URL`) on the `dashboard` service. The gateways in
`safenest-f1/backend/app/gateways/neighbors.py` are the only code that calls a neighbor.

## Known limits
- The stubs are demo stand-ins: the F3 "AI" uses a fixed type → severity map, and device history for the uptime
  chart is approximated per day.
- The password-reset e-mail goes to the server log and `GET /api/v1/dev/outbox` (there is no mail service in this
  component).
- Marker clustering on the map is not implemented (120 homes render fine).
