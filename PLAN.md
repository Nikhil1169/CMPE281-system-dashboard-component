# SafeNest System Dashboard (F1): Build Plan

Status: **draft, waiting for approval**. Source of truth: `SafeNest_component_design.pdf`, Part II (pp. 1–41).
The paper fixes the functions, contracts, class names and rules. The design brief sets the look.

## 1. What gets built

| Part | Content |
|---|---|
| **Dashboard service (F1)** | FastAPI. Every endpoint in Tables 7–9 (A1–A9, H1–H9, D1–D13) under `/api/v1`, plus the `/ws/v1/live` channel (Table 10). Uses the paper's class names: `AuthRouter/Service`, `MapRouter/Service`, `StatsRouter/Service`, `ReportRouter/Service`, `AccessPolicy`, `StatusRule`, `Cache`, `F2Gateway/F3Gateway/F4Gateway` (httpx + circuit breaker: 2 s timeout, 1 read retry, opens after 5 failures in 30 s), `LiveHub`, `Connection`, `EventBridge`, `JobWorker`, `ReportBuilder`, `RollupTask`. |
| **Neighbor stubs** | F2 device manager, F3 alert monitor and F4 data management, implementing **only** the endpoints in Table 12. Postgres holds their data (SQLite fallback). F2 and F3 publish on `evt:house:{id}` exactly as in "Event routing". Each has its own base URL in config (`F2_URL`, `F3_URL`, `F4_URL`). Pointing one at a teammate's real service is a one-line change. |
| **Simulator** | `scripts/simulate.py`: creates alerts through F3 and flips device states through F2 at a set rate, or on demand with `make alert`. |
| **Web client** | React 18 + TS + Vite. Paper client classes: `CityMapPage`, `FloorMapPage`, `HouseSheetPage`, `RoomProfilePanel`, `ChartsPage`, `ReportsPage`, `HouseStore`, `AuthStore`, `ApiClient`, `LiveClient`. Pages call hooks, hooks call `ApiClient` (Fig. 5 layering). |
| **Live path** | simulator → F3 stub → Redis `evt:house:{id}` → `EventBridge` (drops cache, recomputes `house.status`) → `LiveHub.publish` (seq, `recent:{topic}` replay) → WebSocket → `HouseStore.applyEvent` → pin, row and room animate. Target < 1 s, measured in a test. |

**Screens:** the 8 must-haves plus the pages the paper's functions require: Login (+ forgot/reset), City map, Floor map, Device list, Alerts & charts (+ alert detail), Home data sheet, Room profile, Reports, Settings (subscriptions, contacts, billing, preferences), Owner home (F1.7), Staff operations (F1.8), System health / audit (F1.16). Role routing follows Decision Table 4.

## 2. Design direction

- **Base:** Vercel DESIGN.md, adapted into `DESIGN.md` at the project root. Changes from Vercel: keep the near-white canvas, ink type, hairlines and the `#0070f3` blue for actions and links **only**. Drop the mesh gradients. Replace its blue "success" with the paper's status set. Add a dark theme (surface ladder borrowed from Linear's DESIGN.md). Raise body text to 16 px and controls to 44 px. All pairs at ≥ 4.5:1 contrast.
- **Status system (one token set for pins, rooms, badges, chart slices):** red = concerning, octagon · yellow = warning, triangle · green = good, filled circle · gray = no data, hollow circle. Always paired with a word.
- **Tools:** Impeccable for everything (`init` after DESIGN.md exists, `hooks on`, then critique/audit/typeset/layout/colorize/animate/polish/harden). Taste Skill on the login screen only. tailwind + shadcn/ui as the base. Motion for animation. Aceternity accents copied in: number ticker, spotlight on summary tiles, animated tabs, subtle login/home background. **Recharts** for all charts: the paper names it (Table 3), and it supports Brush, legend toggles, gradients and animated updates.
- **Not used:** Skiper UI, Three.js/shaders/liquid-glass, img2threejs, Animmaster.

## 3. File layout

```
CMPE281/
├─ docker-compose.yml        # postgres, redis, stubs, dashboard, web (nginx)
├─ Makefile                  # demo, dev, dev-lite, test, alert, seed, screenshots
├─ README.md  DEMO_SCRIPT.md  DESIGN.md  PRODUCT.md  TRACEABILITY.md  DEPLOY_EC2.md
├─ backend/
│  ├─ app/
│  │  ├─ main.py  config.py  errors.py        # error body = Table 14
│  │  ├─ routers/   auth.py map.py houses.py stats.py reports.py settings.py health.py live.py
│  │  ├─ services/  auth_service.py map_service.py stats_service.py report_service.py
│  │  ├─ rules/     status_rule.py room_rule.py alert_actions.py landing_rule.py report_check.py access_policy.py
│  │  ├─ gateways/  base.py(breaker) f2_gateway.py f3_gateway.py f4_gateway.py
│  │  ├─ live/      live_hub.py connection.py event_bridge.py bus.py(redis | in-memory)
│  │  ├─ jobs/      job_worker.py report_builder.py rollup_task.py
│  │  └─ infra/     cache.py session_store.py rate_limit.py idempotency.py storage.py
│  └─ tests/        unit/ (one file per rule + service) contract/ (one per endpoint group) live/ (ws, <1 s)
├─ stubs/           f2_devices/ f3_alerts/ f4_data/ seed.py  # seeded San Jose homes, rooms, devices, alerts
├─ scripts/         simulate.py
├─ frontend/
│  ├─ src/
│  │  ├─ pages/     Login CityMap FloorMap DeviceList Alerts AlertDetail HouseSheet RoomProfile
│  │  │             OwnerHome StaffOps Reports Settings SystemHealth
│  │  ├─ hooks/  store/(HouseStore, AuthStore)  api/(ApiClient, LiveClient)
│  │  ├─ components/ ui/(shadcn) status/ charts/ map/ motion/ aceternity/
│  │  └─ styles/tokens.css
│  ├─ tests/ (Vitest)   e2e/ (Playwright Test: login → map → live alert → ack)
└─ screenshots/        before/ after/ + live-alert recording
```

## 4. Milestones (tests run after each one)

1. **Backend core:** rules + services + routers against fake gateways. pytest for all 5 decision tables and every service function.
2. **Stubs + seed:** F2/F3/F4 stubs, Postgres/SQLite, about 120 seeded San Jose homes, 3 demo users per role. Contract tests for every endpoint.
3. **Frontend screens:** DESIGN.md → `/impeccable init` → `hooks on` → all screens. Playwright CLI screenshots at 1440 and 1280 px.
4. **Live updates:** WebSocket auth/subscribe/resume/ping, reconnect banner, animations. WS test asserts < 1 s.
5. **Tests:** Vitest components, Playwright e2e, coverage. `make test` prints one summary.
6. **Docker/deploy:** compose, `make demo`, EC2 notes. Then the design pass: before/after for map, alerts and charts. DEMO_SCRIPT.md is updated whenever the UI changes.

## 5. Decisions I made (paper settles them or they're low-risk)

- **Reports:** CSV **and** PDF (F1.12 says "CSV or PDF"; ReportLab per Table 3).
- **Dashboard has no database of its own** (§3.8). Sessions, cache, seq and replay live in Redis (in-memory fallback). Everything durable lives in the F4 stub.
- **`make dev-lite`** (no Docker): one process with the stubs mounted, SQLite, an in-memory bus. The in-memory bus can't cross processes, so this mode is single-process.
- **Geocoder:** offline lookup of seeded San Jose addresses. On a miss, the data sheet asks the user to click the map (Table 15 failure rule).
- **Alert clips:** a generated sample WAV plus a snapshot image served via a signed URL.
- **Gray pin shape:** hollow circle (the paper doesn't give one).
