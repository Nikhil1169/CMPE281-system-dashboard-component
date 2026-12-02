# Traceability: paper function → code → endpoint → test

Paper: *SafeNest Detailed Component Design*, Part II System Dashboard (F1). Paths are relative to the repo root.
Tests: `B:` = `safenest-f1/backend/tests/...` (pytest), `F:` = `safenest-f1/frontend/src/test/components.test.tsx` (Vitest), `FP:` = `safenest-f1/frontend/src/test/f3-pages.test.tsx` and `platform-pages.test.tsx` (Vitest page tests against a stubbed API, `src/test/pageHarness.tsx`), `E2E:` = `safenest-f1/frontend/e2e/main-scenario.spec.ts` (Playwright).

## Functions F1.1 – F1.16 (Table 1)

| F1.x | Function | Backend (service / rule) | Endpoint(s) | Web client page | Tests |
|---|---|---|---|---|---|
| F1.1 | Login and session | `app/services/auth_service.py` (AuthService.verify / issue / rotate / revoke) | A1 `POST /auth/login`, A2 `POST /auth/refresh`, A3 `POST /auth/logout`, A5/A6 password forgot/reset | `pages/Login.tsx`, `pages/Reset.tsx`, `api/ApiClient.ts` (refresh once on 401) | B: `contract::TestA_Auth` (shape, 400, 401, 423 lock after 5, rotation + reuse ends session, logout, reset 400/410/204); F: `ApiClient` refresh; E2E login |
| F1.2 | Role routing and menu | `app/rules/landing_rule.py` (Decision Table 4, menus) | A4 `GET /auth/me` (`menu`, `landing`) | `App.tsx` Landing, `components/layout/AppShell.tsx` | B: `unit::TestLanding` R1–R5; `contract::test_A4_me`; E2E owner lands on `/home/H-1042` |
| F1.3 | City map view | `app/services/map_service.py` MapService.markers (Algorithm 2), `app/rules/status_rule.py` (Decision Table 1) | H1 `GET /map/houses` (bbox, status, q, page, size ≤ 500) | `pages/CityMap.tsx` | B: `unit::TestHouseStatus` R1–R6; `contract::test_H1_*` (shape, counts, filter, search, bbox, 400, scope); E2E red pin |
| F1.4 | Home floor map | `app/services/house_service.py` floorplan / save_floorplan | H6 `GET`, H7 `PUT /houses/{id}/floorplan` (400 overlap) | `pages/FloorMap.tsx` (rooms by status, devices by x/y, drag layout) | B: `contract::test_H6_*`, `test_H7_*`; `unit::TestOverlap` |
| F1.5 | Home data sheet | MapService.create / close, geocode, geo router | H2 `GET`, H3 `POST /houses` (Idempotency-Key, 409 address), H4 `PUT` (version, 409), H5 `DELETE` (staff, reason, 409 open emergency), D11/D12 contacts ; `GET /geo/search`, `GET /geo/reverse` (address suggestions and the address at the pin: Photon/OpenStreetMap, offline street list as fallback) | `pages/HouseSheet.tsx` (validate, locate, click-to-place, draggable pin), `components/AddressSearch.tsx` | B: `contract::test_H2..H5_*`; `unit::TestGeocode`; `contract::test_geo`; F: `HouseSheetPage.validate`, `address-search.test` |
| F1.6 | Room monitoring profile | HouseService.get_profile / save_profile (Algorithm 5), `app/rules/room_rule.py` (Decision Table 2) | H8 `GET`, H9 `PUT .../rooms/{roomId}/monitoring` (202 pending, 403 locked, 409 version, 502) | `pages/RoomProfile.tsx` (Pending → Applied) | B: `unit::TestRoomRule` R1–R5; `contract::test_H8/H9_*`; `live::test_room_profile_pending_then_applied` |
| F1.7 | Owner summary | StatsService.owner (cache:own 30 s, partial) | D1 `GET /dashboard/owner/{houseId}` | `pages/OwnerHome.tsx` | B: `contract::test_D1_*`; E2E summary turns Concerning live |
| F1.8 | Staff operations view | StatsService.admin (cache:adm 30 s) + `stats.tick` | D2 `GET /dashboard/admin/stats` | `pages/StaffOps.tsx`, staff status strip | B: `contract::test_D2_admin_stats` |
| F1.9 | Alert and device charts | StatsService.buckets (Algorithm 6) / devices, RollupTask | D3 `GET /stats/alerts`, D4 `GET /stats/devices` | `pages/Alerts.tsx`, `components/charts/AlertCharts.tsx` | B: `contract::test_D3_*` (9 period × group combos, sums, shares), `test_D4_*`; `unit::TestBuckets`; F: pie legend; E2E period switch + slice filter |
| F1.10 | Alert list and actions | HouseService.alert_action, `app/rules/alert_actions.py` (Decision Table 3) | `GET /alerts`, `GET /alerts/{id}`, `PATCH /alerts/{id}` (F3 APIs through F1), signed clip `GET /media/...` | `pages/Alerts.tsx` AlertList, `pages/AlertDetail.tsx` | B: `unit::TestAlertActions` R1–R6; `contract::test_alert_list_scope_and_actions`, `test_alert_detail_and_signed_clip`; F: AlertList buttons; E2E acknowledge |
| F1.11 | Device list | F2 gateway calls with access check | `GET/POST /houses/{id}/devices`, `PUT/DELETE /devices/{id}`, `POST /devices/{id}/wifi-test` | `pages/DeviceList.tsx`, `components/DeviceForms.tsx` | B: `contract::test_device_add_update_delete`, `test_device_team_cannot_touch_unassigned` |
| F1.12 | Reports | ReportService.submit (Decision Table 5), JobWorker, ReportBuilder (CSV + PDF, 3.8.5) | D5 `POST /reports`, D6 `GET /reports/{jobId}`, D7 `GET /reports`, signed `GET /files/...` | `pages/Reports.tsx` | B: `unit::TestReportCheck` R1–R5, `TestReportBuilder`, `TestSignedLinks`; `contract::test_D5_*`, `test_D6_*`; `live::test_report_ready_event` |
| F1.13 | Live updates | `app/live/live_hub.py` (LiveHub, Connection, EventBridge, Algorithm 4), `app/routers/live.py` | WSS `/ws/v1/live` (auth, subscribe, unsubscribe, resume, ping; alert.created/updated, house.status, device.state, stats.tick, report.ready) | `api/LiveClient.ts` (reconnect 1,2,4…30 s + resume), `store/HouseStore.ts`, `hooks/useLiveSync.ts` | B: `live::*` (auth first, scope filter, < 1 s, house.status, resume, ping), `unit::TestLiveHub` (seq, replay, slow conn drops stats.tick only); F: HouseStore.applyEvent; E2E live in 366 ms |
| F1.14 | Subscriptions, contacts, billing | settings router (needs emergency contact) | D8 `GET`, D9 `POST`, D10 `DELETE /houses/{id}/subscriptions`, D11/D12 contacts, D13 `GET /billing/{houseId}`, alert rules (F3) | `pages/Settings.tsx` | B: `contract::test_D8_D9_D10_*`, `test_D9_needs_emergency_contact`, `test_D11_D12_*`, `test_D13_*` |
| F1.15 | Preferences | F4 dashboard_prefs | A7 `GET`, A8 `PUT /users/me/preferences` | `pages/Settings.tsx` Preferences, theme toggle | B: `contract::test_A7_A8_preferences` |
| F1.16 | Audit and health | F4Gateway.audit on login, exports, changes, 403s; A9 | A9 `GET /health` (503 when Redis down), `GET /system/health` (staff) | `pages/SystemHealth.tsx` | B: `contract::test_A9_health`, `test_system_health_staff_only` |

## Decision tables (section D)

| Table | Code | Tests |
|---|---|---|
| 21 House status color | `app/rules/status_rule.py` StatusRule.house_status | `unit/test_decision_tables.py::TestHouseStatus` (R1–R6 + boundaries) |
| 22 Room monitoring | `app/rules/room_rule.py` check_room_profile | `::TestRoomRule` (R1–R5 + subscription) |
| 23 Alert actions | `app/rules/alert_actions.py` allowed_actions | `::TestAlertActions` (R1–R6) |
| 24 Landing page | `app/rules/landing_rule.py` landing_page | `::TestLanding` (R1–R5) |
| 25 Report request | `app/rules/report_check.py` check_report | `::TestReportCheck` (R1–R5) |
| 13 Access matrix | `app/rules/access_policy.py` MATRIX / AccessPolicy | `::TestAccessPolicy` + contract 403 tests |

## Class names (Fig. 6 – 8)

Server: `AuthRouter`→`routers/auth.py`, `MapRouter`→`routers/houses.py`, `StatsRouter`→`routers/stats.py`, `ReportRouter`→`routers/reports.py`, `AuthService`, `MapService`, `StatsService`, `ReportService`, `StatusRule`, `AccessPolicy`, `Cache`, `F2Gateway`/`F3Gateway`/`F4Gateway` (`gateways/neighbors.py`), `LiveHub`, `Connection`, `EventBridge`, `JobWorker`, `RollupTask`, `ReportBuilder`.
Client: `CityMapPage`, `FloorMapPage`, `HouseSheetPage`, `RoomProfilePanel` (page `RoomProfile.tsx`), `ChartsPage` (page `Alerts.tsx`), `ReportsPage`, `HouseStore`, `AuthStore`, `ApiClient`, `LiveClient`.

## Differences from the paper and additions

| Item | Paper | Implementation | Why |
|---|---|---|---|
| Chart rollups | MongoDB `stats_rollups` (3.8.3) | Real F4: MongoDB `stats_rollups`, as the paper says (`safenest-f4/service/app/routers/rollups.py`). The F4 stub (`make dev`, F1 tests) keeps them in a PostgreSQL table with the same document shape | The stub had no MongoDB |
| Report/clip files | S3 signed URLs, 300 s | `STORAGE=disk` HMAC-signed links valid 300 s (`app/infra/storage.py`); `STORAGE=s3` gives real S3 presigned URLs | Local runs without AWS |
| Batch reads | Algorithm 2 calls `F2.states(ids)`, `F3.openAlerts(ids)` | F2 `GET /devices/state?houseIds=` (real F2 and the stub); F3 **L5** `GET /alerts/open?houseIds=` (paper Table 38) | The paper's algorithm needs a batch read; Table 12 lists only per-house calls |
| Alert / device APIs in the browser | Pages use "F3 alert APIs", "F2 device APIs" (Table 26) | Passed through F1 at `/api/v1/alerts…`, `/api/v1/houses/{id}/devices…`, `/api/v1/devices/{id}…` with the access checks | Browser never calls a neighbor directly (Fig. 5 layering) |
| Contacts / subscriptions in F4 | Owned by data management | F4 stub `/houses/{id}/contacts`, `/houses/{id}/subscriptions` | Table 12 does not list them; they are F4 data |
| Room setup after Add home | Table 16 "room setup" | New homes get a default 5-room layout the device team can move | A floor map needs rooms |
| Gray pin shape | Not specified | Hollow circle | Color never alone |
| Simulator endpoints | — | Real F2: `POST /api/v1/sim/devices/{id}/state` (stops or resumes the device's heartbeats in the MQTT simulator). Stubs (`make dev`): `POST /f3/sim/alerts`, `POST /f2/sim/devices/{id}/state` | Live demo |
| Password reset e-mail | Shared notification service | Link written to the log and `GET /api/v1/dev/outbox` | No mail service in this component |
| Remote-party alert link | Role "Alert link" (Table 13), page "Alert detail" | **Addition, not in the paper.** `POST /api/v1/alerts/{id}/link` (owner/staff who see it) returns a signed JWT link valid 24 h; `GET /api/v1/alert-link/{token}` returns a read-only summary of that one alert (no house id, no address, no actions; 410 expired, 404 invalid). Code: `safenest-f1/backend/app/routers/alert_link.py`, `safenest-f1/frontend/src/pages/AlertLink.tsx`, "Share read-only link" on Alert detail. Test: `contract::TestAlertLink` | The paper defines the role but no endpoint; the paper also lets the link acknowledge, the user asked for read-only |

## Integration with the real alert monitor (F3, `safenest-f3/`)

The dashboard calls the real F3 (`F3_URL=http://f3:8000`); F1's F3 stub (`safenest-f1/backend/stubs/f3_alerts.py`) now speaks the same contract and is used only by `make dev` and the F1 tests.
Tests: `B:contract/test_f3_integration.py` (F1 side), `safenest-f3/tests/test_platform.py` (F3 side).

| Item | Paper | Implementation | Why |
|---|---|---|---|
| Service token | Table 38 role "sv"; P21 "service forwards the authenticated creator context" | F1 signs a 120 s HS256 JWT per call (`aud: f3`, the user's id, role and houses; role `service` for background work) with the platform `JWT_SECRET` (`app/gateways/actor.py`). F3 accepts it next to its own tokens (`safenest-f3/backend/app/auth.py`) and scopes every query by it. F3's own e-mail login is off when `JWT_SECRET` is set | The paper names the role but no token format |
| Field names | F1 3.8.5: `time`, `acknowledgedBy`, `resolvedAt`; F3 L1/L2: `createdAt`, `ackBy`, `history` | The F3 gateway (`f3_alert` in `app/gateways/neighbors.py`) adds F1's names and builds F1's timeline from F3's history; F3's fields stay in the answer | Both papers are binding for their own component |
| Alert actions | F1 Table 23 (who may act); F3 Table 45 (which transition) | F1 checks Table 23, then sends L3 `{action, version}`. Where Table 23 lets staff resolve or dismiss an alert that Table 45 only allows after acknowledgement, F1 first acknowledges it in the staff member's name (`f3_steps`). A stale version gives 409 "Someone else changed this alert" | The two tables differ; this honours both |
| Escalated status | F1 Tables 21/23 know new, notified, acknowledged | `escalated` (F3 Table 45) counts as open and unacknowledged: red/yellow color, acknowledge allowed | Otherwise an escalated emergency would look closed (a false green) |
| Hidden alerts | Table 23 R6: hide | F3 answers 403 for another house's alert; the gateway turns it into 404 | Do not reveal that the alert exists |
| L1 limits | L1: one value per filter, `size` ≤ 200 | For several statuses, a room, open-only or pages over 200 the gateway reads all L1 pages and filters in F1 (at most 20 000 alerts) | F1's pages and charts need these filters |
| Audio clip | P15 signed link, 5 min | F3's signed `clipUrl` is served through F1 at `GET /api/v1/alerts/{id}/clip?token=` (no session; F3 checks the token) | The browser talks only to F1 |
| Live alerts | Table 39: `alert.created`/`alert.updated` on `evt:house:{id}` | F3 publishes them on Redis when `REDIS_URL` is set (`safenest-f3/backend/app/ws.py`); merges and status changes are `alert.updated` | F1's live bridge already listens there |
| Shared seed | — | `make seed` writes F1's homes, rooms, devices, contacts and 30-day alert history to a shared volume; F3 loads it (`SEED_FILE`) and adds the care center as each home's last contact | Both components must know the same homes |
| Simulator | — | In Docker `make scenario/alert/simulate` send sound events (F3.1) to F3 `/events`; F3's classifier and rules decide the alert. With the real F3 a cough is *safety* (F3 Table 43), so the home turns yellow | The alert monitor owns detection |
| F3 storage | Table 40: F3 persists through F4 (P10, P24, P25) | F3 keeps its own SQLite. New alerts are therefore not in the F4 stub's event store, so charts older than the live window come from the seeded history | Kept for now (user decision); P24 exists in the real F4 for a later step |
| Care-center link | F3 L2 "link" role (Table 13: may acknowledge) | F3's escalation link now points at F1's page (`LINK_URL_TEMPLATE` → `/a/f3:{alertId}:{token}`); F1 reads the alert with F3's own link token and offers **Acknowledge** (`POST /api/v1/alert-link/{token}/acknowledge`). Family links made by F1 stay read-only | One link page for the remote party |
| F3 scenario devices | — | In platform mode F3's scenarios use the microphone of the same room of H-1042 (`_sim_device`), since the demo devices D-210/211/212 do not exist | The shared seed has other device ids |

## Device manager (F2, `safenest-f2/`)

Written by Nikhil from the paper (section III) because Charan's own implementation was not available; committed as
Nikhil. The dashboard calls it at `F2_URL=http://f2:8002/api/v1` with a 120 s JWT (`aud f2`). Records go through F4
(new: `migrations/003_devices.sql`, `routers/devices.py`). Tests: `safenest-f2/tests/` (25: `test_core.py` rules,
`test_api.py` roles and status codes); live check: register → online over MQTT in ~1 s, Wi-Fi test, room profile
Pending → Applied in ~1 s, delete with reason (400 without), `make offline` → home yellow and F3 told.

| Function | Code (`safenest-f2/app/`) | Endpoint / topic | Test (`tests/`) |
|---|---|---|---|
| F2.1 Register | `core.register`; F4 `POST /devices` | V1 `POST /houses/{id}/devices`; `/provision` | `test_register_gives_own_credentials_and_topic`, `test_roles_follow_table_28` |
| F2.2 Update | `core.update`; F4 `PATCH /devices/{id}` | V4 `PUT /devices/{id}` | `test_status_codes` |
| F2.3 Delete | `core.close` (revokes the broker login) | V5 `DELETE /devices/{id}?reason=` | `test_close_revokes_credentials_and_needs_a_reason` |
| F2.4 List and state | `core.house`, `main.out` | V2, V3, V12; batch `GET /devices/state?houseIds=` | `test_owner_sees_only_own_home` |
| F2.5 Configuration | `core.set_config`, `ack`, `rollback`; F4 `/devices/{id}/configs` | V6, V7, V8; `/cmd` + `/ack` | `test_config_is_pending_until_ack_then_applied`, `test_offline_device_gets_its_pending_config_when_back`, `test_invalid_config_is_refused` |
| F2.6 Commands | `core.command`, `sweep` (30 s resend, 10 min expiry); F4 `/command-log` | V9, V10 | `test_commands_refused_offline_and_expire_after_ten_minutes`, `test_command_without_answer_is_sent_once_more_after_30_s`, `test_ack_from_another_device_is_ignored` |
| F2.7 Wi-Fi test | `core.wifi_test` | V11 (408, 409) | `test_wifi_test_answer_and_timeout`, `test_offline_device_wifi_test_is_409` |
| F2.8 Heartbeats, offline | `core.heartbeat`, `sweep`, `mark_offline`, `flush` | `/telemetry`; Redis `device.state`, `evt:device:missed`; F3 `/devices/{id}/missed` | `test_offline_after_three_missed_heartbeats`, `test_no_mass_offline_until_f2_can_hear_the_gateways`, `test_f3_gets_offline_since_and_reminders_while_offline`, `test_heartbeat_keeps_online_and_weak_signal_is_degraded` |
| F2.9 Credentials | `core.rotate` (Mosquitto dynamic security) | V13 | `test_rotate_sets_a_new_key` |
| F2.10 Edge gateway | `core.provision_gateways`, `gateway_status` | V14; `sn/{houseId}/gateway/status` | `test_gateways_get_one_login_and_rule_per_house`, `test_gateway_logins_go_in_small_batches` |
| F2.11 Firmware target | `core.update` → `update` command | V4 `targetFirmware` | live |
| F2.12 Simulator | `sim.py` (one MQTT gateway per home) | MQTT | live (`make offline`, end-to-end checks) |
| Telemetry | `core.flush`; F4 `POST /telemetry` (MongoDB, 14-day TTL) | V12 series | `test_telemetry_is_sampled_and_flushed`, `test_heartbeats_alone_are_written_to_f4_rarely` |

| Item | Paper | Implementation | Why |
|---|---|---|---|
| Broker | EMQX cluster, TLS on 8883 | Mosquitto 2 with the dynamic-security plugin; plain MQTT inside the Docker network, never published | One small instance; same topics, logins and topic rules |
| Telemetry storage | Heartbeats every 30 s | Every heartbeat updates the live state; MongoDB keeps one sample per device every 5 min; `lastSeen` is written to F4 every 5 min, state changes within 15 s | 1,770 devices on a t4g.small |
| Offline after a restart | — | Nothing is judged offline until 3 periods after F2 hears the gateways again | A restart is not a mass outage |
| F3 `device.missed` | eventId, lastSeen, offlineSince | Sent with `offlineSince`, repeated every minute while offline, so F3's own 10-minute rule decides | F3 otherwise fast-forwards (demo mode) |
| F2.10 gating, F2.11 waves | Edge audio/frame gating; staged rollout | Gateway status and logins only; firmware is one `update` command | Devices are simulated |
| Not built | `Idempotency-Key` (V1); 409 old version (V4, V7); 409 stream running (V5) | — | Time |
| Dashboard side | Table 12 F2 calls | `F2Gateway` sends `aud f2` tokens and the delete reason (`gateways/neighbors.py`); `scripts/simulate.py` uses F2 when `F2_URL` is set | — |

## Integration with the real data service (F4, `safenest-f4/`)

The dashboard calls the real F4 (`F4_URL=http://f4:8004/api/v1`). Krishna's service had P2/P3 (read, create), P7, P10, P16 (read), P17–P19 and P24; the endpoints the dashboard also needs were added to it (committed as Nikhil, user decision). F1's F4 stub is used only by `make dev` and the F1 tests.
Tests: `safenest-f4/service/tests/test_platform_api.py` (10, live databases), `B:contract/test_f4_integration.py` (5, adapters); live check of every F4-backed dashboard function per role (map 120/24/2 homes, floor map, room profile, contacts, subscriptions, billing, preferences, reports with PDF download, add/edit/close home, system health and audit).

| Item | Paper | Implementation | Why |
|---|---|---|---|
| Added endpoints | Table 48 P1, P2 filters, P3 PUT/DELETE, P4, P9, P10 from/to, P12, P14, P16 POST, P23 | `routers/users.py`, `rooms.py`, `contacts.py` (with subscriptions), `billing.py`, `rollups.py`, `reports.py` (jobs and preferences); additions to `houses.py`, `events.py`, `audit.py`; schema `migrations/002_platform.sql` (idempotent; RLS on rooms, contacts, subscriptions) | Table 12 lists them as the dashboard's F4 calls |
| JSON names | Table 52 notes: JSON APIs use camelCase | The added endpoints use camelCase. F4's original endpoints keep snake_case (`house_id`); new fields on them follow that. F1's gateway renames top-level keys (`camel_keys`, `f4_house`, `f4_event`, `f4_audit`); MongoDB documents (rollups) are never renamed, because their keys can be data (`glass_break`) | Keeps Krishna's existing contract and the paper's for new work |
| Service token | Table 53: staff or a house list; F4.3 "user token or service token" | F1 sends a 120 s HS256 JWT per call (`aud: f4`) with the user's id, role and houses; F4 accepts the audience (`tenant.py`, tokens without one still pass). Background work (login lookup, map colors, report jobs) uses staff scope as user `0`, because Table 53 has no service role and F4's audit keeps numeric user ids | The paper names no token format |
| User ids | F1 stub ids `U-77` | F4 keeps numeric ids (`users.user_id`); the seed exports `U-77` as `77`, which the dashboard then uses everywhere | F4's schema (Table 51) |
| House list of a user | P1 answer `houseIds` | Owners: active houses with `owner_id` = the user; device team: new table `house_assignments`; staff: none (all) | Table 51 has `houses.owner_id` but no assignment table |
| New home | P2 | The creator's new house joins their token scope at once (in the F4 transaction for its contacts, and in F1 for the default rooms) | RLS would refuse the rooms otherwise |
| Subscriptions | P9 "400 no emergency contact" | Enforced by F4 on subscribe (and still by F1) | Paper error case |
| Billing usage | P23 plan, usage, amount, invoices | Usage counts the house's events of the month in `sensor_events` | F4 has no clip store yet |
| Shared seed | — | `make seed` applies `002_platform.sql`, then `python -m app.platform_seed` loads the dashboard's users (bcrypt hashes), houses, rooms, contacts, subscriptions and device-team assignments into PostgreSQL and the alert history into `sensor_events` | One set of homes for F1, F3, F4 |
| Audit entries | F4.8: every write | F4 now audits its own writes, and F1 still posts its user-level actions (P16), so some actions appear twice (F1's "house.close" and F4's) | Both components follow their papers |
| Device data for F2 | Section III stores devices, configuration versions, the command log and telemetry through data management | `migrations/003_devices.sql` (devices columns, `device_configs`, `device_commands`, RLS), `routers/devices.py` (devices, batch state, configs, command log, telemetry in MongoDB `device_telemetry` with a 14-day TTL); `platform_seed.py` loads the 1,770 seeded devices | F2 keeps no database of its own |
| Not changed | P5, P6, P11, P13, P15, P20–P22, P25 | Not added | Not used by the dashboard; they belong to F2/F3 integration |

## Screens of the alert monitor and data service in the one GUI

Rebuilt with the dashboard's components and DESIGN.md (F3 screens committed as Kunal, F4 screens as Nikhil). The browser calls only F1; F1 checks the role (new groups in `app/rules/access_policy.py`) and calls the neighbor with the user's token.

| Screen (menu) | Paper | Roles | Code | Test |
|---|---|---|---|---|
| Alert detail: what was heard, AI explanation, escalation countdown, escalate by hand, notification log | F3 L2, L4, L9 | countdown: owner and staff; escalate and notifications: staff (L4/L9 are staff) | `frontend/src/pages/f3/AlertInsights.tsx`; `app/routers/alert_monitor.py` | `B:contract/test_neighbor_screens.py`; FP: AlertEvidence, AlertResponse (countdown, escalate body, notification log, closed alert) |
| AI models (staff) | F3 L10, L11 | staff | `pages/f3/Models.tsx` | same; FP: evaluate, progress, evaluation details, deploy (active not offered), failed health check, roll back, 403 stops polling |
| Daily routine | F3 L8, Table 46 | owner (own homes), staff | `pages/f3/Routine.tsx` | same; FP: limit is above 0.8 (0.80 = usual), < 7 days, table view, house choice, check opens the alert |
| Simulator (staff) | F3 operations (the home gateway's stand-in) | staff | `pages/f3/Simulator.tsx` | same; FP: scenarios, follow switch, repeat event, custom sound body, AI outage, device missed, errors |
| Care-center link | F3 Table 13 "link" | anyone with the link | `pages/AlertLink.tsx`, `app/routers/alert_link.py` | same |
| Backups (staff) | F4 P18 | staff | `pages/Backups.tsx`, `app/routers/data_admin.py` | same; FP: job states as words, start, refusal, RESTORE guard, 403 stops polling |
| System health: Databases card | F4 P17 | staff | `pages/SystemHealth.tsx` | live check |

Phone bottom bar (paper 5.1, below 768 px): a role with more than five entries gets four plus **More**; FP checks the entries per role (`menu_for`), navigation, Escape and the current-page mark. Layout at 390 px is checked by `make audit` (`scripts/audit/platform_audit.mjs`), which Vitest cannot do.

Notes: F3's own house-rules screen is replaced by Settings > Alert rules (M2). F4's restore is a recorded request in this demo (Krishna's service says so); backups are real `pg_dump` / `mongodump` runs. Escalation by hand is a secondary button, so the page keeps one main action (Acknowledge).
