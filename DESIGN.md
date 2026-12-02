# SafeNest Dashboard — DESIGN.md

Source: **Vercel** DESIGN.md from `~/design-references/awesome-design-md` (light canvas, ink type, hairline borders, one blue
for actions), adapted to the paper's GUI rules (5.1) for a calm, trustworthy, data-heavy care dashboard. The dark theme
borrows **Linear**'s surface ladder. Tokens live in `safenest-f1/frontend/src/index.css`.

## 1. Visual theme
Quiet, precise, clinical-but-warm. Near-white canvas, white cards with a hairline ring instead of heavy shadows, ink text.
Color is reserved for **status**; everything else is neutral, so a red pin is the loudest thing on any screen.
Changes from Vercel: no mesh gradients (they compete with status); Vercel's blue "success" is dropped (blue = action only);
body text raised to 16 px and controls to 44 px for older users.

## 2. Color roles
| Role | Light | Dark | Use |
|---|---|---|---|
| canvas `--bg` | #fafafa | #08090a | page |
| surface | #ffffff | #0f1011 | cards, panels |
| surface-2 / 3 | #f5f5f5 / #ededed | #151617 / #1c1d1f | wells, hover, skeletons |
| ink / body / muted | #171717 / #3f3f3f / #626262 | #f7f8f8 / #d0d6e0 / #9aa0a8 | text (muted ≥ 4.5:1 on surface) |
| hairline / strong | #e8e8e8 / #c9c9c9 | #23252a / #3e3e44 | borders |
| **accent** | #0070f3 | #3291ff | buttons and links **only** |
| status red | #d92d20 (ink #b42318) | #f2554a | Concerning · octagon |
| status yellow | #e8a317 (ink #8a5300) | #f2b632 | Warning · triangle |
| status green | #12a150 (ink #0b7a3b) | #2bc46b | Good · filled circle |
| status gray | #8f8f8f (ink #595959) | #8a8f98 | No data · hollow circle |
| severity security | #e5700b | #f28c3a | diamond (between emergency red and safety yellow) |

Rule: **color is never alone** — every status color comes with its word and its shape (pins, rooms, badges, chart legends).
Alert types keep one fixed hue (a step of their severity color) in every chart.

## 3. Typography
Geist (Vercel's face) with Geist Mono for ids. Body 16/24. Page title 28/1.15 semibold, −0.02em. Card title 15 semibold.
Metric numbers 28–34 semibold, tabular figures. Plain words: "Acknowledge", not "ACK".

## 4. Components
Buttons 44 px (36 px small), radius 8, primary = accent, secondary = white + strong hairline, ghost, danger (status red).
Inputs 44 px, radius 8, focus ring accent/15. Cards radius 12 with a 1 px ring. Pills (status, severity) radius full.
Segmented control with a sliding active pill (Motion `layoutId`) for Day/Week/Month and tabs.
Delete and Close ask for a reason **and** a typed confirmation.

## 5. Layout
Top bar (logo, search, bell, theme, user menu) · role menu on the left (240 px) · content max 1440. Staff pages add a status
strip. Below 768 px the left menu becomes a bottom bar and the map/charts take the full width. Spacing on a 4 px grid;
page gutter 32 px desktop, 16 px phone.

## 6. Depth
Flat: hairline rings for cards, one soft shadow for popovers/dialogs/house card. Dark theme uses the Linear ladder, no shadows.

## 7. Motion
Motion (framer) for page entry (6 px rise, 220 ms), staggered cards (50 ms), animated tabs, number tickers (800 ms ease-out),
new alert rows (slide in + 4 s highlight), room/device state fades (450 ms), pin shape/color cross-fade with a short pulse;
red pins keep a soft 1.8 s pulse. Only transform and opacity animate. `prefers-reduced-motion` turns movement off.
Nothing animates before information is shown; live events update in place and never move the page.

## 8. Do / Don't
Do: one main action per page; skeletons, never blank; empty states say what to do next; tables for screen readers behind charts.
Don't: blue for status; color without word/shape; gradients behind data; animate layout properties; hide numbers behind hovers.
