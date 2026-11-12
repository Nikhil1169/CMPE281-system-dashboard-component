# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: house owners and their families. They may not be technical and may be older. They check one home (sometimes two) where an older relative lives, often on a laptop or phone, and act when something is wrong.
Secondary: the edge IoT device team, who place and fix devices in the homes assigned to them, and the cloud service staff, who watch every home at once, find problem homes and export reports.
Occasional: a remote party, such as a neighbor or relative, who opens one alert from an SMS or e-mail link.

## Product Purpose
SafeNest is the role-aware dashboard of a smart-home and senior-care platform. It shows every home a person may see on a San Jose map, the floor map of each home with its rooms and devices, charts of alerts and device health, and the alert list with acknowledge, resolve and false-alarm actions. It also manages homes, room monitoring, reports, subscriptions and preferences.
Success: a family knows within one second when something is wrong at the home and sees exactly which room. A safety dashboard must never show a false "all is well".

## Positioning
Know within a second, in which room, with privacy built in: there are never cameras in bathrooms or bedrooms, and a user only ever sees the homes they may see.

## Operating Context
- CMPE 281 (SJSU, Group I) course project.
- The design paper `SafeNest_component_design.pdf` (shared with the team, not in the public repo) (Part II, System Dashboard F1) is binding for functions, APIs, data shapes and rules.
- Grading: a live demo, a recorded scenario and a test run on camera.
- Neighbor components (F2 device manager, F3 alert monitor, F4 data management) are stubbed.

## Capabilities and Constraints
- Functions F1.1–F1.16 of the paper. House status: red = concerning, yellow = warning, green = good, gray = no data.
- Live updates reach open pages within 1 second.
- Roles: owner, device team, staff.
- Stack: React + TypeScript + Vite; FastAPI; PostgreSQL; Redis; WebSocket; Leaflet / OpenStreetMap; Recharts; Tailwind + shadcn/ui; Motion.
- Every page loads within 2 seconds.

## Evidence on Hand
- Seeded, illustrative data only: about 120 San Jose homes and 30 days of alerts.
- There are no real customers, testimonials, metrics or pricing, and none may be invented.

## Product Principles
1. Status first: what needs attention is the loudest thing on every screen. Color means status and nothing else.
2. Never a false green. When data is missing, say so, and show gray rather than good.
3. Plain words for non-technical families: "Acknowledge", not "ACK". One main action per page.
4. Live means in place: updates change only the affected pin, room or row and never move the page.
5. Privacy is a rule, not a setting.

## Accessibility & Inclusion
- WCAG AA contrast (4.5:1) in light and dark themes.
- Body text at least 16 px; targets at least 44 px.
- Color is never alone: each status pairs a color with a word and a shape.
- Keyboard reachable throughout; charts have a table view.
- `prefers-reduced-motion` is respected; red alerts can also play a sound.
