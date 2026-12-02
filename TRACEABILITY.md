# Traceability: paper function → code → endpoint → test

Paper: *SafeNest Detailed Component Design*, Part II System Dashboard (F1). Paths are relative to the repo root.
Tests: `B:` = `safenest-f1/backend/tests/...` (pytest), `F:` = `safenest-f1/frontend/src/test/components.test.tsx` (Vitest), `E2E:` = `safenest-f1/frontend/e2e/main-scenario.spec.ts` (Playwright).

## Functions F1.1 – F1.16 (Table 1)

| F1.x | Function | Backend (service / rule) | Endpoint(s) | Web client page | Tests |
|---|---|---|---|---|---|
| F1.1 | Login and session | `app/services/auth_service.py` (AuthService.verify / issue / rotate / revoke) | A1 `POST /auth/login`, A2 `POST /auth/refresh`, A3 `POST /auth/logout`, A5/A6 password forgot/reset | `pages/Login.tsx`, `pages/Reset.tsx`, `api/ApiClient.ts` (refresh once on 401) | B: `contract::TestA_Auth` (shape, 400, 401, 423 lock after 5, rotation + reuse ends session, logout, reset 400/410/204); F: `ApiClient` refresh; E2E login |
| F1.2 | Role routing and menu | `app/rules/landing_rule.py` (Decision Table 4, menus) | A4 `GET /auth/me` (`menu`, `landing`) | `App.tsx` Landing, `components/layout/AppShell.tsx` | B: `unit::TestLanding` R1–R5; `contract::test_A4_me`; E2E owner lands on `/home/H-1042` |
| F1.3 | City map view | `app/services/map_service.py` MapService.markers (Algorithm 2), `app/rules/status_rule.py` (Decision Table 1) | H1 `GET /map/houses` (bbox, status, q, page, size ≤ 500) | `pages/CityMap.tsx` | B: `unit::TestHouseStatus` R1–R6; `contract::test_H1_*` (shape, counts, filter, search, bbox, 400, scope); E2E red pin |
| F1.4 | Home floor map | `app/services/house_service.py` floorplan / save_floorplan | H6 `GET`, H7 `PUT /houses/{id}/floorplan` (400 overlap) | `pages/FloorMap.tsx` (rooms by status, devices by x/y, drag layout) | B: `contract::test_H6_*`, `test_H7_*`; `unit::TestOverlap` |
| F1.5 | Home data sheet | MapService.create / close, geocode | H2 `GET`, H3 `POST /houses` (Idempotency-Key, 409 address), H4 `PUT` (version, 409), H5 `DELETE` (staff, reason, 409 open emergency), D11/D12 contacts | `pages/HouseSheet.tsx` (validate, locate, click-to-place) | B: `contract::test_H2..H5_*`; `unit::TestGeocode`; F: `HouseSheetPage.validate` |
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
| Chart rollups | MongoDB `stats_rollups` (3.8.3) | PostgreSQL table `stats_rollups` in the **F4 stub**, same document shape (Fig. 23) in a JSON column | Agreed with the team lead; response shape is identical, so the real F4 can replace the stub with no dashboard change |
| Report/clip files | S3 signed URLs, 300 s | `STORAGE=disk` HMAC-signed links valid 300 s (`app/infra/storage.py`); `STORAGE=s3` gives real S3 presigned URLs | Local runs without AWS |
| Batch reads | Algorithm 2 calls `F2.states(ids)`, `F3.openAlerts(ids)` | F2 stub `GET /devices/state?houseIds=`; F3 `GET /alerts?houseIds=&open=true` | The paper's algorithm needs a batch read; Table 12 lists only per-house calls |
| Alert / device APIs in the browser | Pages use "F3 alert APIs", "F2 device APIs" (Table 26) | Passed through F1 at `/api/v1/alerts…`, `/api/v1/houses/{id}/devices…`, `/api/v1/devices/{id}…` with the access checks | Browser never calls a neighbor directly (Fig. 5 layering) |
| Contacts / subscriptions in F4 | Owned by data management | F4 stub `/houses/{id}/contacts`, `/houses/{id}/subscriptions` | Table 12 does not list them; they are F4 data |
| Room setup after Add home | Table 16 "room setup" | New homes get a default 5-room layout the device team can move | A floor map needs rooms |
| Gray pin shape | Not specified | Hollow circle | Color never alone |
| Simulator endpoints | — | `POST /f3/sim/alerts`, `POST /f2/sim/devices/{id}/state` on the stubs only | Live demo |
| Password reset e-mail | Shared notification service | Link written to the log and `GET /api/v1/dev/outbox` | No mail service in this component |
| Remote-party alert link | Role "Alert link" (Table 13), page "Alert detail" | **Addition, not in the paper.** `POST /api/v1/alerts/{id}/link` (owner/staff who see it) returns a signed JWT link valid 24 h; `GET /api/v1/alert-link/{token}` returns a read-only summary of that one alert (no house id, no address, no actions; 410 expired, 404 invalid). Code: `safenest-f1/backend/app/routers/alert_link.py`, `safenest-f1/frontend/src/pages/AlertLink.tsx`, "Share read-only link" on Alert detail. Test: `contract::TestAlertLink` | The paper defines the role but no endpoint; the paper also lets the link acknowledge, the user asked for read-only |
