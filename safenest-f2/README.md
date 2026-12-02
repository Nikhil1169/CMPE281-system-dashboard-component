# SafeNest Device Manager (F2)

The Home IoT Device Manager of *SafeNest Detailed Component Design*, section III (component owner: Charan Sai
Gandham). **This implementation was written by Nikhil Raj Singh from the paper for the platform integration,
because Charan's own implementation was not available.** It keeps the paper's names: functions F2.1–F2.12, the REST
API V1–V15 (Table 28) and the MQTT topics (Table 29).

```
 dashboard (F1) ──REST, JWT aud f2──► F2 API (FastAPI :8002) ──► F4: devices, device_configs, device_commands,
                                       │  DeviceManager (core.py)        audit log (PostgreSQL), telemetry (MongoDB)
                                       │  ├─ Redis: dev:state:{id}, device.state on evt:house:{houseId},
                                       │  │         device.missed on evt:device:missed
                                       │  └─ F3: POST /devices/{id}/missed (offlineSince)
                                       ▼
                     Mosquitto (MQTT, dynamic-security plugin) ◄──► simulator: one edge gateway per home (sim.py)
```

## What it does
| Paper | Here |
|---|---|
| F2.1 Register (V1) | Checks the type and serial (409 if used), stores the record in F4 and creates the device's broker login: username = deviceId, role `device` with the topic rule `sn/+/%u/#`, so a device can only use its own topics. The key is returned once; F4 keeps only its SHA-256 hash. The first configuration goes out on `/provision` and the home's gateway adopts the device |
| F2.2 / F2.3 Update, delete (V4, V5) | Update name, room, position, type or target firmware. Delete needs a reason (400 without), closes the record, **revokes the login at once** and stops the device. Both are audited in F4 |
| F2.4 List and state (V2, V3, V12) | The stored record joined with live state (online, degraded, offline, registered). V12 with `from`/`to` returns the telemetry series from MongoDB |
| F2.5 Configuration (V6–V8) | Validates (sensitivity 1–5, sample rate), stores a new numbered version (older pending ones are superseded), sends it on `/cmd`. It stays **Pending until the device answers on `/ack`**, then becomes Applied, and the dashboard marks the room Applied. An offline device gets the pending version when it is back. Rollback makes a new version from an old one |
| F2.6 Commands (V9, V10) | `reboot`, `startStream`, `stopStream`, `applyConfig`, `update`. Refused while the device is offline (409). The command log is in F4. The device must answer within 30 s, or the command is sent once more (`attempts` 2); it expires after 10 minutes (`expiresAt` is in the message, so the device never runs it late) and is then `timeout` |
| F2.7 Wi-Fi test (V11) | Sends `wifi_test`, waits for the `/ack` with signal and latency; 408 if no answer, 409 if offline |
| F2.8 Heartbeats | `/telemetry` every 30 s (QoS 0). **Offline after 3 missed heartbeats**: state in F4, `device.state` to the dashboard (the home turns yellow after its own 10-minute rule), `device.missed` to the alert monitor with `offlineSince`, repeated every minute while it lasts, so F3 applies its own threshold. Signal below −80 dBm = degraded. After a restart nothing is judged offline until the gateways had three periods to report |
| F2.9 Credentials (V13) | New key on request; the old one stops working at once |
| F2.10 Edge gateway (V14) | Each home's gateway has its own login limited to `sn/{houseId}/#` and reports its link quality, buffered items and device count on `sn/{houseId}/gateway/status` |
| F2.11 Firmware target | Setting `targetFirmware` sends an `update` command; the device reports the new version |
| F2.12 Simulator | `python -m app.sim`: one MQTT connection per home gateway with its own login. Heartbeats for every running device, answers to commands and configurations, adopts new devices from `/provision`, follows demo controls on `sim/control/{houseId}` |
| V15 Health | `/health`: broker, Redis, F4 records loaded (503 otherwise) |

Roles follow Table 28 (dt device team, st staff, ow owner, sv the dashboard's service): an owner only reads their own
homes, a device team member only works on assigned homes, and the house scope is checked again here, whatever the
dashboard checked. Extra endpoints for the dashboard and the demo: `GET /api/v1/devices/state?houseIds=` (batch read
for the map, Algorithm 2) and `POST /api/v1/sim/devices/{id}/state` (simulator only: stop or resume a device).

## Run and test
It runs inside the platform stack (`make demo` at the repo root: services `mosquitto`, `f2`, `f2-sim`).
```bash
make test-f2          # 25 tests: rules with a fake clock and fake F4/F3/Redis/MQTT, and the API's roles and status codes
make offline          # a device stops its heartbeats; watch the home turn yellow on the map
```
Settings (environment): `HEARTBEAT_SEC` 30, `MISSED_LIMIT` 3, `COMMAND_TTL_SEC` 600, `ACK_TIMEOUT_SEC` 30,
`TELEMETRY_EVERY_SEC` 300, `F4_URL`, `F3_URL`, `REDIS_URL`, `MQTT_HOST`, `MQTT_ADMIN_PASSWORD`, `GATEWAY_SECRET`,
`JWT_SECRET`.

## Differences from the paper
- MQTT runs without TLS inside the Docker network; the paper's TLS on 8883 is for devices on the internet. The
  `mqtt` answer of V1 shows the paper's public host and port.
- Mosquitto instead of the paper's EMQX cluster (same topics, per-device logins and topic rules).
- One telemetry sample per device every 5 minutes goes to MongoDB (14-day TTL), not every heartbeat; the live state
  keeps every heartbeat.
- F2.10 audio and frame gating is not built (devices are simulated; sound events go to F3 directly), and F2.11 is a
  single command, not staged rollout waves.
- Not built: `Idempotency-Key` on V1, the version check of V4 and V7 (409 old version), and V5's 409 while a stream
  is running.
