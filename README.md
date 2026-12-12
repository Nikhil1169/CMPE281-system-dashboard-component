# SafeNest — smart homes and senior care platform

CMPE 281, Group I. SafeNest watches over older adults living at home: devices in each room report sounds and
states, an AI labels what was heard, the right people are told, and staff run the whole fleet from one dashboard.
This repo holds the components of *SafeNest Detailed Component Design* (shared with the team separately, not in
this repo) as **one platform with one GUI**. Each component keeps its paper names for functions, APIs, JSON
shapes, classes and decision tables.

**Demo video (6 min, narrated):** [SafeNest running on AWS EC2, every scenario with its real alert sound, and the AWS console](https://github.com/Nikhil1169/CMPE281-system-dashboard-component/releases/tag/demo-video) (attached to a GitHub release, so the repo itself stays free of videos).

| | Component | Owner | Folder | State here |
|---|---|---|---|---|
| F1 | System Dashboard: the GUI for every role, login, maps, alerts, reports, live updates | Nikhil Raj Singh | [`safenest-f1/`](safenest-f1/) | real |
| F2 | Device Manager: devices, MQTT credentials, heartbeats, configuration, commands, gateways | Charan Sai Gandham (design) | [`safenest-f2/`](safenest-f2/) | real; **written by Nikhil from the paper (section III)**, because Charan's own implementation was not available for the integration |
| F3 | Alert Tracking and Monitoring: AI sound labels, house rules, notifications, escalation, routine patterns, AI models | Kunal Keshav Singh Sahni | [`safenest-f3/`](safenest-f3/) | real, imported with its git history |
| F4 | Data Management: PostgreSQL with row-level security, MongoDB, Redis, audit log, backups | Krishna Panjiyar | [`safenest-f4/`](safenest-f4/) | real, imported with its git history |

## How it fits together

```
 browser ──► web (nginx :8080) ──► F1 dashboard (FastAPI :8000) ──┬──► F3 alert monitor (FastAPI :8003, SQLite, Ollama or mock)
              React SPA            one login, role checks,        ├──► F4 data service (FastAPI :8004, PostgreSQL 15 + RLS, MongoDB 7)
                                   WebSocket live channel         └──► F2 device manager (FastAPI :8002) ◄── MQTT ──► Mosquitto
                                   Redis 7: cache, sessions, pub/sub        │ records via F4                     ▲
                                                                            └ device.state on Redis   device simulator: one
                                                                                                      gateway per home (MQTT)
```
- The browser only talks to F1. F1 checks the role and the home (paper Table 23), then calls a neighbour with a
  short-lived service token (`aud f2` / `aud f3` / `aud f4`). All neighbour calls go through
  `safenest-f1/backend/app/gateways/neighbors.py`.
- All F3 and F4 screens are rebuilt inside the one GUI (alert evidence and escalation, AI models, daily routine,
  simulator, backups, database health). F3's own login and web UI are off in platform mode.
- Devices speak MQTT only (`sn/{houseId}/{deviceId}/telemetry|ack|status|cmd|provision`). Each device has its own
  broker login, limited to its own topics; F2 creates and revokes them. A simulator plays one edge gateway per home:
  heartbeats every 30 s, answers to commands and configuration versions. F2 marks a device offline after 3 missed
  heartbeats and tells the dashboard (live) and the alert monitor.
- The stubs write one seed (`platform_seed.json` on a shared volume) that F2 (through F4), F3 and F4 load, so all
  components start from the same homes, people and devices.

| | |
|---|---|
| Web client | React 19, TypeScript, Vite, Tailwind 4, Radix, Motion, Recharts, Leaflet + OpenStreetMap |
| F1 service | Python 3.11, FastAPI, Pydantic, httpx with a circuit breaker, Redis 7, WebSocket, ReportLab |
| F2 service | Python 3.11, FastAPI, aiomqtt, Mosquitto 2 (dynamic-security plugin), Redis pub/sub; records in F4 |
| F3 service | Python 3.12, FastAPI, SQLite, Ollama (local LLM) or a keyword mock classifier |
| F4 service | Python 3.11, FastAPI, asyncpg, PostgreSQL 15 with row-level security, MongoDB 7, Redis |
| Tests | pytest (+coverage), Vitest + Testing Library, Playwright |

## Run it

**One command (Docker):**
```bash
make demo          # builds and starts every service, then seeds ~120 San Jose homes everywhere
open http://localhost:8080
make scenario      # live demo: a cough, then glass breaking in the Lopez kitchen (sent to the real F3)
```
`make seed` resets all data (F1 stubs, Redis, F2, F3, F4); run it before a demo. `make down` stops the stack.
`make offline` stops one device's heartbeats in the simulator: F2 marks it offline and the home turns yellow.

| Service | Port | Notes |
|---|---|---|
| web (nginx + the GUI) | 8080 | the only address a user needs |
| dashboard (F1) | 8000 | API docs at `/docs` |
| device manager (F2) | 8002 | API under `/api/v1`; MQTT broker internal only |
| alert monitor (F3) | 8003 | |
| data service (F4) | 8004 | API under `/api/v1` |
| stubs (seed writer) | 9000 | writes the shared seed; also the stand-in neighbours for `make dev` |
| postgres (F4), stubs-db (F1 stubs), mongo, redis | internal | |

**Without Docker** (F1 only, with in-process stubs for F2, F3 and F4; SQLite and in-memory Redis):
```bash
make install       # uv sync + pnpm install + Playwright browser
make dev           # API http://localhost:8000, web http://localhost:5173
STUBS_URL=http://localhost:8000/stubs make scenario
```

Accounts (password `SafeNest2026!`):

| E-mail | Role | Lands on (Decision Table 4) |
|---|---|---|
| maria@example.com | owner, 1 home (H-1042 Lopez home) | her home |
| james@example.com | owner, 2 homes | his map |
| newowner@example.com | owner, 0 homes | Add home |
| dev@safenest.io | device team, 24 assigned homes | city map |
| staff@safenest.io | cloud service staff | Operations |

Demo helpers: `make alert` (one emergency), `make offline` (a device offline for 15 min, the home turns yellow),
`make simulate` (random events, ~6 per minute), `make scenario` (the demo storyline). Staff can also drive F3 from the
**Simulator** page. The click-by-click demo is in [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## Deploy on AWS (EC2)
The whole platform runs on one t4g.small instance; only nginx on port 80 is public. See [DEPLOY_EC2.md](DEPLOY_EC2.md).
```bash
scripts/ec2/start.sh     # start the stopped instance, print the URL (the public IP changes each start)
scripts/ec2/demo.sh offline | online | alert | seed
scripts/ec2/stop.sh      # stop billing for compute; scripts/ec2/teardown.sh deletes everything
```

## Tests

```bash
make test          # every suite, one summary (start the stack first for the F4 suite)
make test-f3       # or one suite: test-backend, test-frontend, test-e2e, test-f2, test-f3, test-f4
make audit         # full browser audit through :8080 (~6 min, stack up); reseeds afterwards
```
`make test` runs:
- **F1:** 178 pytest tests (decision tables and the access matrix, the backend functions, a contract test for every
  endpoint, the WebSocket live channel, the F3/F4 integration and their screens), about 92 % coverage. Then 49 Vitest
  tests (shared components, plus the alert evidence, AI models, daily routine, simulator, backups and phone menu
  pages against a stubbed API), and the Playwright end-to-end main scenario, which measures the live-update delay.
- **F2:** 25 pytest tests: the offline rule and its start-up grace, configuration Pending → Applied on `/ack`,
  command expiry, the Wi-Fi test timeout, credentials, gateway logins, and the API's roles and house scope.
- **F3:** 108 pytest tests with the mock classifier.
- **F4:** 22 pytest tests against the running PostgreSQL, MongoDB and Redis (skipped when the stack is down).

`make audit` signs in as every role and opens every page at 1440, 1280 and 390 px, in light and dark. On each page it
checks for console errors, failed API calls, horizontal scroll and the content the page must show. It then runs every
scenario end to end (simulator, escalation to the care-center link, AI deploy and rollback, backup and guarded restore,
CSV report). It fails if any check fails. Screenshots and `results.json` go to `test-results/audit/`.

## Layout

```
safenest-f1/   backend/   app/ (routers, services, rules, gateways, live, jobs)  stubs/  scripts/simulate.py  tests/
               frontend/  src/pages/ (one file per screen; f3/ = the alert monitor's screens)  src/api/  e2e/
               DEPLOY_EC2.md  PLAN.md  screenshots/
safenest-f2/   app/ (core.py rules, main.py API, broker.py MQTT, sim.py simulator)  mosquitto/  tests/
safenest-f3/   backend/ (FastAPI app)  ai/  simulator/  tests/  docs/   Kunal's alert monitor (its own web/ UI is unused)
safenest-f4/   service/ (FastAPI app, migrations/, tests/)        Krishna's data service
docker-compose.yml  docker-compose.ec2.yml  Makefile  scripts/test_all.sh  scripts/audit/  scripts/ec2/  TRACEABILITY.md  DEMO_SCRIPT.md  DESIGN.md  PRODUCT.md
```

## Documents
- [TRACEABILITY.md](TRACEABILITY.md): paper function → file → endpoint → test for F1, how F3 and F4 are wired in,
  and every difference from the paper.
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md): the timed click-by-click demo.
- [DESIGN.md](DESIGN.md) and [PRODUCT.md](PRODUCT.md): the visual system and the product brief for the one GUI.
- [DEPLOY_EC2.md](DEPLOY_EC2.md): the whole platform on one EC2 instance (start, stop, delete) and the production
  shape on AWS.
- [safenest-f2/README.md](safenest-f2/README.md): the device manager on its own.
- [safenest-f3/README.md](safenest-f3/README.md) (+ `docs/DECISIONS.md`, `docs/COMPLIANCE.md`): the alert monitor on
  its own. Its screenshots and demo video are in [the original repo](https://github.com/kunal768/safenest-alert-monitor).
- [safenest-f4/README.md](safenest-f4/README.md) (+ `ARCHITECTURE.md`, `SUBMISSION.md`): the data service on its own.

## Known limits
- F2 was written by us from the paper, not by its owner. Device MQTT runs without TLS inside the Docker network (the
  paper's 8883 with TLS is for devices on the internet). Firmware rollout (F2.11) is a single command, not staged
  waves. Telemetry is stored as one sample per device every 5 minutes.
- The stack (and the EC2 demo) uses F3's mock classifier, not a real Ollama model, and F3 still reports `llama3.2:3b` as the model
  name. F3 keeps its own SQLite database and does not write alerts to F4.
- F4's restore is recorded, not replayed; backups are real `pg_dump` / `mongodump` runs.
- Tested in Chromium only, at phone and desktop widths; not with Firefox, Safari, tablets or a screen reader.
- The password-reset e-mail goes to the server log and `GET /api/v1/dev/outbox`; there is no mail service.
