# DEMO_SCRIPT — SafeNest System Dashboard (F1), 6 minutes

**Before recording**
- `make demo`, then open http://localhost:8080 at 1440×900. Use Chrome with the window maximized.
- Keep a terminal next to the browser, in the project folder.
- Without Docker: run `make dev`, open http://localhost:5173, and add `STUBS_URL=http://localhost:8000/stubs` to every `make scenario` / `make alert` / `make offline` command.
- Password for every account: `SafeNest2026!`. The login page has a button for each demo account.

| Time | Do (click by click) | Say / show | Function, API |
|---|---|---|---|
| **0:00** | Open the login page. Point at the live preview on the left: the kitchen of a home turns red and a glass-break row slides in. Type a wrong password for `james@example.com` once. | "One login for every role." The error shows how many tries are left before a 15-minute lock. | F1.1 · A1 401, lock rule |
| 0:20 | Click **Owner, 1 home**, then **Sign in**. | Maria has one home, so Decision Table 4 sends her straight to **Owner home**. Point at the green *Good* status, *Devices online 15/15*, *Alerts today* and the 24-hour activity chart. | F1.2 · A4, F1.7 · D1 |
| 0:45 | In the terminal: `make scenario`. | First a cough in the bedroom (info): the house stays green and a row slides into *Latest alerts*. Then glass breaks in the kitchen: **within a second, with no refresh**, the status turns to *Concerning* with an octagon, the counter ticks up, a toast appears and the bell shows 1. | F1.13 · WebSocket alert.created, house.status |
| 1:15 | Click **Floor map**. | The kitchen is red and pulsing, and the other rooms are green. Devices sit at their real positions. Each room says whether its camera is locked. Click **Kitchen** to open its panel with the open glass-break alert and its 2 devices. | F1.4 · H6 |
| 1:40 | In the room panel, click **Room monitoring profile**. Set sensitivity to 4 and click **Apply**. | The state shows **Pending**, then flips to **Applied** about 1.5 s later, when the device confirms. Go back, open **Bathroom**, and point at *Camera locked off*: the switch is not even shown (Decision Table 2). | F1.6 · H8, H9, device.state |
| 2:05 | Click **Alerts** in the left menu. | Pie, bar and line charts for this home. Click **Day**, **Week**, **Month**: the charts animate between them. Switch the group to **Type**, then **Room**. Hover a bar to highlight one series. Click a legend chip to hide that series. Drag the handles under the line chart to zoom. | F1.9 · D3, D4 |
| 2:35 | Click the **Emergency** slice of the pie. | The list below filters to emergencies. Click the glass-break row, then press **Acknowledge** and play the audio clip. **Resolve** appears only after acknowledging (Decision Table 3). Click **Share read-only link** and open it in a private window: it shows only that one alert, with no login. | F1.10 · F3 alert APIs, addition |
| 3:05 | Click **Reports**, choose **Weekly** and **PDF**, then click **Generate**. | A progress bar runs and the row becomes *Ready* (the report.ready event arrives). Click **Download** and show the PDF: title page, pie by type, bar by day, alert table. Generate a **CSV** too. | F1.12 · D5, D6, D7 |
| 3:25 | Click **Settings**. | *Subscriptions*: cancel **Video**, and it ends at the end of the month. *Contacts*: try to remove the only emergency contact and save; it is refused. *Billing* and *Preferences*: switch the theme to **Dark** and save. | F1.14, F1.15 · D8–D13, A7, A8 |
| 3:50 | Log out from the user menu. Log in as **Service staff**. | Staff land on **Operations**: homes by color with animated counters, alerts per hour, AI latency, server load. The status strip under the top bar updates every 10 s (stats.tick). | F1.8 · D2 |
| 4:10 | Click **Homes & map**, search "Nguyen", click **H-1002 Nguyen home** (green). In the terminal: `make offline`. | The full San Jose map: red octagons, yellow triangles, green circles, gray rings. A device of H-1002 went offline 15 minutes ago (more than 10), so the pin cross-fades from a green circle to a yellow triangle live (Decision Table 1, R5). Filter by **Warning**: it is in the list. Click the pin for the house card, then **Edit**. | F1.3 · H1, H2 |
| 4:35 | Back on the map, click **Add a home**. Fill in the form with address `500 Story Rd`, ZIP `95122` and one emergency contact. Click **Add home**. | The address is geocoded and you land on the new home's floor map, with 5 default rooms and a gray (no data) status. For an unknown street, the form asks you to click the map. As staff, open **Edit**, then **Close home**: it needs a reason and the typed id. | F1.5 · H3, H4, H5 |
| 4:55 | Log in as **Device team**. On a floor map, click **Edit layout**, drag a device, then click **Save layout**. Open **Device list** and **Add device**, **Update** it, run the **connection test**, then **Delete** it (reason plus typed id). | Only the 24 assigned homes are visible. Opening `H-1110` gives *You may not open this page*, and the attempt is audited. | F1.11 · F2 device APIs, H7, access rules |
| 5:20 | As staff, open **System health**. | Redis, F2, F3 and F4 are up with their circuit breakers. The audit log shows the logins, the export and the refused attempt. | F1.16 · A9 |
| **5:30** | Terminal: `make test`. | 146 backend tests (decision tables, every endpoint, WebSocket < 1 s), 13 frontend component tests and the Playwright end-to-end run. The summary prints coverage and the measured live delay. | component unit demo |

**Recorded live-alert clip**: `make record` (the stack must be running) saves `screenshots/video/live-alert.webm`; an MP4 copy is in the same folder.

**Recorded scenario demo**: record 0:00–2:35 plus the reports step. For the live-alert close-up, keep the map and `make alert` side by side.
