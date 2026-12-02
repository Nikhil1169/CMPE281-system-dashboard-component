# DEMO_SCRIPT: SafeNest on AWS EC2, in the professor's order (a)–(g), about 15 minutes

**Before class (10 minutes early)**
1. `scripts/ec2/start.sh` on the laptop (about 3 min). It prints the URL, `http://<new public IP>` (the IP changes
   on every start). Open it in Chrome at 1440×900, window maximized.
2. `scripts/ec2/demo.sh seed` (about 1 min): fresh data. Wait 90 s after the start before `offline` (heartbeats).
3. Keep a terminal in the project folder next to the browser. Password for every account: `SafeNest2026!`; the
   login page has a button for each demo account.
4. Slides: `presentation/SLIDES.md` (+ `images/`). Sections (a)–(f) are mostly slides; show the live page named in
   each row when you reach it.
5. Afterwards: `scripts/ec2/stop.sh`. After grading: `scripts/ec2/teardown.sh`.

**If the EC2 page is slow or down:** `scripts/ec2/demo.sh status`. Fallback: `make demo` on the laptop and
http://localhost:8080 (same data and the same clicks; the `demo.sh` commands become `make offline` / `make alert`).

## (a) Introduction (1 min)
| Show | Say |
|---|---|
| Slides 1–3; the login page with its live preview | Older adults living alone: falls, glass breaking, a stove left on, a device that stops reporting. SafeNest listens in each room, an AI labels the sound, the right people are told and escalated to, and staff run 120 homes from one dashboard. Four components, one per member: F1 dashboard (Nikhil), F2 device manager (Charan's design; written by Nikhil for the integration), F3 alert monitor (Kunal), F4 data management (Krishna). |

## (b) System infrastructure, features and components (2 min)
| Show | Say |
|---|---|
| Architecture slide | Browser → nginx → F1 (FastAPI) → F2, F3 and F4 over REST with 120 s service tokens; Redis pub/sub for live updates (WebSocket to the browser); devices on MQTT (Mosquitto). PostgreSQL with row-level security, MongoDB and Redis behind F4. |
| Live: log in as **Service staff** → **System health** | Every neighbour is up with its circuit breaker: Redis, **F2 (`f2:8002`)**, F3 (`f3:8000`), F4 (`f4:8004`). The Databases card shows F4's PostgreSQL and MongoDB figures. |
| Live: **Device list** of H-1042 | 15 devices, all reporting heartbeats over MQTT every 30 s through the home's edge gateway (simulated: 118 gateways, 1,770 devices). |

## (c) Built-in AI features and models (2 min)
| Show | Say |
|---|---|
| Live: **Simulator** → **A fall**, open the alert | F3 classifies the sound description ("Heavy thud…") with a confidence; the alert page shows what was heard, the AI's reason, model and latency, and the escalation countdown. Emergency needs confidence ≥ 0.85; rules merge repeats within 10 min. |
| Live: **AI models** | Model registry: **Evaluate** a model on 40 labelled sounds (accuracy, precision, recall, confusion table), deploy a version with a health check and automatic rollback (register `llama9:70b` and deploy it: it ends *Failed*, the old one keeps serving). |
| Live: **Daily routine** | Today's activity against the 14-day usual pattern; alert when the score is above 0.8 two days in a row. |
| Say honestly | On EC2 F3 runs its mock classifier (no GPU for a local LLM on a t4g.small). The mock still reports `llama3.2:3b` as the model name; with Ollama the same code uses the real model. |

## (d) Cloud system design (1.5 min)
| Show | Say |
|---|---|
| Slides: EC2 demo setup, production design | This demo: one t4g.small (2 vCPU, 2 GB) running 12 containers, only port 80 public, secrets in a server-side `.env`, images shipped from the laptop (arm64). Stopped between uses: only the disk bills. Production (paper): ALB + Auto Scaling for F1 and F2, EMQX/IoT Core behind an NLB on 8883 with TLS, RDS PostgreSQL Multi-AZ, ElastiCache, DocumentDB, S3 for reports and backups, CloudWatch. See DEPLOY_EC2.md. |

## (e) Big data and technology used (1.5 min)
| Show | Say |
|---|---|
| Slides: data stores, scale | 120 homes, 1,770 devices sending a heartbeat every 30 s (≈ 3,500 MQTT messages a minute); telemetry samples in MongoDB with a 14-day TTL; sensor events and rollups in MongoDB; users, homes, devices, configuration versions and the command log in PostgreSQL with row-level security per home; Redis for cache, sessions and pub/sub. |
| Live: **Reports** → Weekly, CSV → Generate | A report job in F4 over the event history; the file comes back as a signed link valid 5 minutes. |
| Live: **Backups** → Back up PostgreSQL | A real `pg_dump` run by F4. |

## (f) GUI design (1 min)
| Show | Say |
|---|---|
| Live: Maria's **Owner home**, then the user menu → Dark theme; resize to phone width | One GUI for every role (owner, family, device team, staff, care-center link). Status never uses color alone (circle, triangle, octagon, ring). Light and dark, desktop and phone (bottom bar with **More**). The audit opens every page as every role at 1440, 1280 and 390 px, light and dark: 581 checks pass on the EC2 deployment. |

## (g) Scenario-based demos (6 min)
| Time | Do | Show / say | Function |
|---|---|---|---|
| 0:00 | Log out. Log in as **Owner, 1 home** (Maria). | Decision Table 4 sends her straight to **Owner home**: *Good*, *Devices online 15/15*, the 24-hour chart. | F1.2, F1.7 |
| 0:20 | Terminal: `scripts/ec2/demo.sh alert`. | A sound event (glass breaking in the kitchen) goes to F3: **within a second, with no refresh**, the status turns *Concerning* (octagon), a row slides in, a toast appears, the bell shows 1. If nobody acknowledges within 20 s, F3 escalates. | F3.1–F3.6 · Redis → WebSocket |
| 0:50 | **Floor map** → **Kitchen** → **Room monitoring profile**: sensitivity 4, **Apply**. | F2 stores configuration version n+1 and sends it to the microphone over MQTT. **Pending**, then **Applied** about a second later, when the device answers on `/ack`. Bathroom: *Camera locked off* (Decision Table 2). | F1.6 · F2.5 (V7, `/cmd`, `/ack`) |
| 1:20 | **Alerts**: Day/Week/Month, click the **Emergency** slice, open the glass-break alert, **Acknowledge**, play the clip. **Share read-only link** → private window. | Charts filter; timeline from F3's history; **Resolve** only after acknowledging; the link shows only that one alert, no login. | F1.9, F1.10 |
| 2:00 | **Settings** → *Alert rules*: turn off e-mail for *Cough*, **Save rules**; *Contacts*: try to remove the only emergency contact. | Rules are stored by F3; emergency sounds cannot be switched off; the last emergency contact cannot be removed. | F1.14 · F3 L6/L7 |
| 2:30 | Log in as **Service staff** → **Homes & map**, search **`H-1002`** (one pin, green *Good*; "Nguyen" matches four homes and H-1092 is red). Terminal: `scripts/ec2/demo.sh offline`. | In the simulator one device of H-1002 stops its heartbeats (back-dated 15 min). F2 marks it offline, publishes `device.state`, tells F3: the pin cross-fades from a green circle to a **yellow triangle** live (Decision Table 1, R5: offline > 10 min). Then `scripts/ec2/demo.sh online`: heartbeats resume, the device is online again. | F2.8 · F1.3 |
| 3:20 | Log in as **Device team** → **Device list** (an assigned home) → **Add device** (microphone, a room). | F2 registers it, creates its own MQTT login limited to `sn/{home}/{device}/#` and sends `/provision`; the home's gateway adopts it and it shows **online** within about a second. **Connection test**: F2 sends `wifi_test`, the device answers with signal and latency. **Delete** it: a reason is required, and its login is revoked at once. | F1.11 · F2.1, F2.3, F2.7 |
| 4:00 | Device team: type `<site>/houses/H-1110/devices` in the address bar (H-1110 is not assigned, so it is not in their list). | *You may not open this page*; the attempt is audited. F2 checks the house scope again on its own. | access rules |
| 4:15 | Staff: **Simulator**, switch on *Open the alert after sending*, then **A fall**. On the alert: **Acknowledge**, then *Escalate to* **Care center** → **Escalate now**. | The fall arrives already *Escalated* (nobody answered: F3 paged the next contact by itself). F3 allows a manual escalation only from new, notified or acknowledged, so *Escalate now* appears after **Acknowledge**. Toast *Escalated to care center*, notification log (push and SMS per contact) and a **Care-center link**. The fall is in Maria's home, so her home stays *Concerning* until it is resolved. | F3 L2, L4, L9 |
| 4:45 | **Add a home**: type `500 Story`, pick *500 Story Road, San Jose, CA 95122*; drag the pin a little; name and one emergency contact; **Add home**. | Suggestions as you type (OpenStreetMap, 2–3 s); the pick fills city, state, ZIP and drops the pin; dragging the pin rewrites the address (the house number stays on the same street). Lands on the new home's floor map with 5 default rooms, gray status. | F1.5 |
| 5:15 | **System health** → audit log. | Logins, the export, the refused attempt, the device added and removed (F2's audit entries in F4). | F1.16 · F4 P16 |
| 5:30 | (Optional) Terminal: show the last `make test` summary. | F1 178 backend + 49 frontend + 2 end-to-end, F2 25, F3 108, F4 22, all passing; 581/581 UI audit checks on EC2. | tests |
