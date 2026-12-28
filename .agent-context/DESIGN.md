# DESIGN

## Design Philosophy

Precision industrial control-room aesthetic: dark, calm, high-contrast telemetry surfaces where **color carries semantic meaning only** (status alerts stand out immediately against an obsidian-slate canvas), numbers align vertically without jitter (`tabular-nums`), and the 3D digital twin dominates the visual hierarchy as the primary spatial anchor.

## Design Principles

- Simplicity
- Consistency
- Accessibility
- Usability
- Predictable behaviour
- Minimal unnecessary complexity
- Honest telemetry representation (explicitly distinguish `STALE` and `DISCONNECTED` from `NORMAL`)

## Visual Identity

- **Primary Colours (Light Mode — extracted from the owner's Personal Brand System PDF; mood-based rules excluded):**
  - Ivory (canvas & light-glass base): `#F7F4ED` (60% visual weight)
  - Marine Navy (primary text, headings, structural racks): `#172A3A` (`13.4:1` contrast on Ivory)
  - Soft Sky Blue (data bus, active pills, temperature accent): `#B9DCEB` (ink/line shade `#2B6782`)
  - Near Black (reserved for high-contrast hardware accents): `#171717`
- **Supporting & Semantic Colours (strictly brand palette; always paired with text labels):**
  - `NORMAL`: Muted Olive `#7C8464` (text `#4A5337`, luminous LED tint `#A3B382`)
  - `WARNING` & **Electricity Bus**: Sand Beige `#D8C3A5` (ink/pulse shade `#8F6C3D` / `#7C5625`)
  - `FAULT` & alert telemetry burst: Burgundy `#6B2638` (Ivory `#F7F4ED` text on solid badge)
  - `STALE` / packet timeout: Dusty Pink `#D9A9B7` (ink `#8A4A5E` dashed)
- **Glass Material:** Apple-style light frosted translucent glass (`backdrop-filter: blur(26px) saturate(1.65)` over translucent `#FFFFFF`/`#F7F4ED`/`#EBE5D9` gradient, crisp white `1 px` specular rim, soft Marine Navy drop shadow), with opaque `#F7F4ED` fallback under `@supports not` and `@media (prefers-reduced-transparency: reduce)`.
- **3D Studio Lighting:** Warm Ivory `#F7F4ED` cyclorama background, whisper-soft Sand/Navy floor grid (`#d8d1c2` / `#b8b0a0`), and subtle directional floor shadows (`shadowMaterial opacity={0.14}`).
- **Typography (bundled offline via `@fontsource/*`; zero CDN requests):**
  - Display / identity titles (`h1`, panel headings): `Cormorant Garamond`
  - UI body & controls: `Manrope`
  - Numeric telemetry, KPIs, labels (`font-variant-numeric: tabular-nums`): `Inter`
- **Iconography:** Minimal inline geometric status dots and bus-line swatches.
- **Spacing:** `4 px` base scale (`8 px`, `12 px`, `16 px`).
- **Component Style:** Rounded frosted-glass cards (`18 px` radius) and capsule pill controls (`999 px` radius).

## Interface Structure

Full-viewport (`100vw × 100vh`) 3-rack interconnected 3D Digital Twin stage with translucent Apple-style glass HUD overlays positioned strictly around the perimeter so `BUS HUB`, `RACK 02`, `RACK 01`, `RACK 03`, and the single overhead **Data & Power Bus** remain unobstructed:
1. **Top Floating Glass Bar (single row on desktop):** `TwinSight-3D`, inline KPI chips (`FPS`, `LAT p50/p95`, `DROP`, `STALE`, `ALERT`), `LIVE` / `RECONNECTING` badge, `SRC` pill, `Nyquist 15 Hz` badge, and `Hide HUD` toggle (also bound to keyboard shortcut **`H`**).
2. **Center Full-Viewport 3D Stage (`RackScene.jsx`):**
   - `BUS HUB` (`PDU · CORE SW`) feeding **one overhead Electricity Bus (`Sand Beige #D8C3A5`)** and **one overhead Data Bus (`Soft Sky Blue #B9DCEB`)** with piecewise-linear `THREE.CurvePath` animated flow pulses (`0` per-frame allocations) and inter-rack cross-connect fiber links.
   - `RACK 02` (compute peer, simulated), `RACK 01` (live OpenCV/FastAPI `U01`–`U08` blades + damped motorized inspection rail), and `RACK 03` (storage/edge peer, simulated).
3. **Left Floating Glass Column (`268 px`):** `Shared Bus & R1 Target` readout (`Power Bus (Est)` kW, `Data Bus (Est)` pkt/s) + collapsible `Controls & Alerts` dock (`Power Flow`, `Data Flow`, `Bus Overview`, `Focus R1`, `Inject Fault (U06)`, `Drop U02`, `Burst Drop (5)`, `Clear All`, `Demo Video` / `Webcam 0`, expandable `Custom` mode selector, and clickable last-30 s alert replay feed).
4. **Right Floating Glass Column (`312 px`):** Collapsible `Telemetry & FFT` dock with `Auto` / `U01`–`U08` focus pills, status summary, Temperature (°C), Vibration Peak (Hz), and Live Hann-FFT Spectrum (`0–15 Hz`).
5. **Bottom-Center Glass Pill Strip:** Semantic status & bus key (`NORMAL`, `WARNING`, `FAULT`, `STALE`, `DATA BUS`, `POWER BUS`) + compact `30 fps · 15 Hz Nyquist · HFR-scalable` note.

## Interaction Behaviour

- **Navigation:** Single-page view with zero modal nesting; click any 3D unit blade, unit pill, or alert-log row to lock/focus inspection on that unit (click `Auto-Follow` to return to automatic fault tracking).
- **User Inputs:** Fault injection controls (`Inject Fault (U06)`, unit/fault selector), `Simulate Drop (U02)` toggle, `Burst Drop (5 pkts)`, `Clear All`, and source toggle (`Demo Video` / `Webcam 0`).
- **Loading States:** Clean initial `"Connecting to telemetry stream..."` indicator while WebSocket handshakes; neutral rack state before the first payload arrives (never flash false `NORMAL` green before data arrives).
- **Error States:**
  - WebGL init/context-loss error caught by `SceneErrorBoundary.jsx`, keeping charts and controls operational.
  - WebSocket disconnect shows `RECONNECTING` state (`1.5 s` backoff) while preserving last values and marking units `STALE` past `2.0 s`.
  - Webcam unavailable shows non-blocking inline notice explaining automatic fallback to `demo_rack.mp4`.
- **Empty States:** Alert replay log renders `"No alert transitions in the last 30 s"` when all units stay nominal.
- **Notifications:** Non-blocking inline alert rows (`aria-live="polite"`) and status badges; no intrusive popup toasts blocking the 3D rack.
- **Confirmation Dialogues:** None needed for reversible local demo controls (`Clear All` is non-destructive and immediately reversible).

## Responsive Behaviour

- **Desktop / Presenter Laptop (`>= 1200 px`):** Side-by-side 3D canvas (~60% width) + stacked charts (~40% width), bottom replay log & controls visible without excessive scrolling.
- **Compact Laptop / Split-Screen (`768–1199 px`):** Tighter paddings, 2-column chart grid below or beside reduced-height 3D canvas.
- **Narrow Viewport (`< 768 px`):** Vertical stack (KPIs → 3D canvas → Charts → Controls/Log), horizontal scroll prevented.

## Accessibility

- **Keyboard Navigation:** All unit focus pills, demo control buttons, source toggle, and alert-log entries are native focusable `<button>` elements operable via `Tab`, `Enter`, and `Space`.
- **Screen Reader Compatibility:** Semantic landmarks (`header`, `main`, `section`), descriptive button labels, `aria-pressed` on toggle controls, `aria-live="polite"` on the alert log and connection status.
- **Colour Contrast:** Ensure text/surface contrast meets WCAG AA (`>= 4.5:1` for body text, `>= 3:1` for large text/status indicators); never encode status by color alone (always pair with text labels `NORMAL` / `WARNING` / `FAULT` / `STALE`).
- **Focus Indicators:** High-visibility `:focus-visible` outlines on interactive controls.
- **Motion Sensitivity:** Respect `prefers-reduced-motion` by toning down LED blink/pulse animation intensity when requested by the OS.

## Design Restrictions

- Do not use external font/CDN assets that could fail in an offline demo room.
- Do not fabricate fake telemetry before WebSocket connection or hide stale data as green.
- Do not allocate `new THREE.*()` geometries/materials inside `useFrame`.
- Do not allow Recharts history buffers to grow unbounded (strictly cap at `60` points).

## Acceptance Criteria

A design change is complete when it follows this dark semantic palette, handles loading/disconnected/stale/empty/error states honestly, keeps `tabular-nums` alignment, stays responsive without overflow, and meets keyboard/contrast/reduced-motion accessibility expectations.
