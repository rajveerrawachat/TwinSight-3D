# DECISIONS

Maintain significant technical decisions using the APCS ADR format.

## ADR-001: Adopt APCS v1.0 Context Layout & Proposed Source Root Mapping

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
The repository uses `e:\hiroshima-projects\twinsight\` as its active root, while `guide_p2_twinsight3d.md` describes `C:\Users\awach\Desktop\Hiroshima\TwinSight-3D` with `backend/`, `frontend/`, `tests/`, and `artifacts/`. APCS v1.0 defines a generic `src/` directory.

### Problem
Reconcile the APCS v1.0 canonical structure with the dual-runtime layout specified in `guide_p2_twinsight3d.md` without losing clarity or duplicating folders.

### Options Considered
1. Put all Python and JS code inside `src/backend/` and `src/frontend/`.
2. Scaffold APCS directories (including empty `src/`) and place runtime apps in `backend/` and `frontend/` matching `guide_p2_twinsight3d.md`.
3. Build everything in `C:\Users\awach\Desktop\Hiroshima\TwinSight-3D`.

### Decision
Adopt APCS v1.0 directly in `e:\hiroshima-projects\twinsight\`, preserving `guide_p2_twinsight3d.md` untouched. Propose Option 2 (`backend/` and `frontend/` at root) for application code once approved, so commands match the guide cleanly.

### Consequences
- Positive: Clear separation of Python and Vite/React runtimes; matches the build guide and workspace root.
- Negative: Root `src/` remains empty unless later repurposed (e.g. if layout is changed to `src/backend` + `src/frontend`).

### Revisit Conditions
Revisit if the project owner prefers nesting application code under `src/` or moving to a different root directory.

---

## ADR-002: React 19 with `@react-three/fiber@^9` and `@react-three/drei@^10`

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
`guide_p2_twinsight3d.md` aligns with React 19 (matching the owner's `portfoliov1` stack).

### Problem
`@react-three/fiber` v8 crashes under React 19 (`Cannot read properties of undefined (reading 'ReactCurrentOwner')`).

### Options Considered
1. Downgrade to React 18 + R3F v8.
2. Use React 19 + `@react-three/fiber@^9` + `@react-three/drei@^10`.

### Decision
Use React 19 paired strictly with `@react-three/fiber@^9` and `@react-three/drei@^10`, verifying `recharts` peer compatibility during install.

### Consequences
- Positive: Modern React 19 compatibility and alignment with existing portfolio code.
- Negative: Requires verifying third-party React 19 peer dependencies (e.g., Recharts version).

### Revisit Conditions
Revisit only if a critical dependency fails React 19 runtime compatibility checks.

---

## ADR-003: Reference-Stabilized Signed-Centroid Hann-FFT vs. Absolute Frame-Diff FFT

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
`guide_p2_twinsight3d.md` suggests running Hann-FFT on either tracked centroid shift or mean absolute frame difference (`|frame_t - frame_{t-1}|`).

### Problem
Absolute frame difference *full-wave rectifies* sinusoidal velocity, doubling the dominant spectral peak from `f` to `2f` (so a `6 Hz` vibration peaks at `12 Hz`, and `9 Hz` aliases past the `15 Hz` Nyquist ceiling). Furthermore, global camera shake contaminates unreferenced centroid tracking.

### Options Considered
1. Absolute frame-diff FFT (suffers `2f` bias and aliasing).
2. Unwindowed signed-centroid FFT (correct fundamental, but suffers spectral leakage on off-bin frequencies).
3. Reference-stabilized signed-centroid displacement (`marker - static_bezel`) + DC removal + Hann window + parabolic sub-bin peak interpolation.

### Decision
Propose Option 3 as the production detector while keeping Options 1 and 2 as explicit ablation baselines inside `eval_detector.py`, and retaining frame-diff energy strictly as a vibration amplitude indicator.

### Consequences
- Positive: Physically accurate peak frequencies up to `15 Hz`, shake rejection, and strong scientific rigor for faculty review.
- Negative: Requires a visible marker/feature and static reference fiducial (synthetic video guarantees both; real webcam targets require ROI alignment).

### Revisit Conditions
Revisit when integrating real industrial video streams without fiducial markers (e.g., switch to dense optical flow or KLT feature tracking relative to rack edges).

---

## ADR-004: Explicit `STALE` State After `2.0 s` and Monotonic `seq` Gap Tracking

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
Real-time telemetry streams can drop packets or lose a sensor node.

### Problem
Silently holding the last `NORMAL` (green) state masks outages and creates false confidence in rack health.

### Options Considered
1. Hold last state silently until reconnect.
2. Delete missing units from the 3D rack.
3. Retain last valid state visually in the 3D rack, increment `droppedCount` on `seq` gaps, and mark silent units `stale: true` (cyan) after `2.0 s`.

### Decision
Propose Option 3 so spatial context is preserved while outages are immediately unmistakable.

### Consequences
- Positive: Safe, honest operator feedback; testable deterministically (`2.0 s ± 0.1 s`).
- Negative: Slight added state-management complexity in `useTelemetry.js`.

### Revisit Conditions
Revisit timeout threshold if target streaming frequency changes significantly from `10 Hz`.

---

## ADR-005: Dedicated Daemon Thread for OpenCV Capture & CV Processing

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
FastAPI serves WebSocket pushes on an `asyncio` event loop.

### Problem
Running `cv2.VideoCapture.read()` directly inside `async def` blocks the event loop and stalls HTTP/WebSocket responsiveness.

### Options Considered
1. Inline capture inside the WebSocket coroutine.
2. Dedicated daemon thread writing a lock-protected latest-frame snapshot consumed by the `10 Hz` WS loop.

### Decision
Propose Option 2 (one background `_VisionWorker` thread with `threading.Lock`).

### Consequences
- Positive: Predictable `10 Hz` WS push cadence, responsive REST fault controls, clean multi-client fan-out.
- Negative: Requires careful lock scoping and clean shutdown inside FastAPI lifespan.

### Revisit Conditions
Revisit with multiprocessing only if CPU CV load ever exceeds single-process GIL budgets (e.g., high-resolution HFR camera feeds).

---

## ADR-006: Synthetic Video (`demo_rack.mp4`) Default with Optional Webcam & ESP32

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
Live demos in seminar rooms suffer from washed-out lighting, missing webcams, or unplugged USB cables.

### Problem
A hardware-dependent default risks live demo failure.

### Options Considered
1. Default to live webcam + physical ESP32.
2. Default to deterministic looping `demo_rack.mp4` + simulated telemetry, with optional UI webcam toggle (auto-fallback) and optional lazy-import `esp32_bridge.py`.

### Decision
Propose Option 2 so the demo works reliably out-of-the-box offline.

### Consequences
- Positive: Zero single-point-of-failure during faculty presentations; `pyserial` excluded from core `.venv`.
- Negative: Less organic than live webcam unless user switches modes.

### Revisit Conditions
Revisit when running dedicated lab testbed trials with fixed lighting and mounted cameras.

---

## ADR-007: Optional `fft_bins` and `humidity_pct` Fields on `/ws/telemetry`

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
`guide_p2_twinsight3d.md` specifies `vib_peak_hz` and `vib_energy` per unit, and mentions live FFT spectrum plotting in `ChartsPanel.jsx` plus ESP32 `humidity` telemetry.

### Problem
A live spectrum bar/area chart requires frequency-bin magnitudes beyond a single peak scalar.

### Options Considered
1. Plot only `vib_peak_hz` time series (no live spectrum).
2. Add optional `fft_bins` (`[{ hz, mag }]`, `0–15 Hz`) and `humidity_pct` fields while keeping every required guide field unchanged.

### Decision
Propose Option 2 as backward-compatible additive fields (awaiting owner confirmation).

### Consequences
- Positive: Enables true live Hann-FFT spectrum visualization and clean ESP32 humidity passthrough.
- Negative: Minor payload size increase (~48 numeric pairs at `10 Hz`, negligible on localhost).

### Revisit Conditions
Revisit if bandwidth constraints apply on remote/low-power links.

---

## ADR-008: Procedural PBR Three.js Rack vs. NVIDIA SimReady OpenUSD Assets

- Status: ACCEPTED
- Date: 2026-12-28
- Decision Owner: Project Owner

### Context
NVIDIA publishes SimReady server-rack and data-center infrastructure assets on Hugging Face (`nvidia/simready-assets`), authored primarily in OpenUSD (`.usd`/`.usda`/`.usdc`) with MDL materials for Isaac Sim / Omniverse physics simulations.

### Problem
Choose between integrating/converting OpenUSD SimReady assets into web `.glb` files vs. crafting modular procedural PBR Three.js geometry for the browser digital twin.

### Options Considered
1. Download and convert `nvidia/simready-assets` OpenUSD/MDL server-rack packs into `.glb`.
2. Build lightweight procedural PBR Three.js geometry with shared static geometries, offline `CanvasTexture` unit decals, per-unit emissive LEDs, spinning fans, and a damped brass lead-screw inspection rail.

### Decision
Adopt Option 2 for the v0.1 laptop-only offline prototype (zero CDN/download overhead, instant load, direct per-unit mesh/LED/fan/vibration animation). Record Option 1 as a future enhancement when a high-fidelity multi-rack Omniverse/USD-to-GLB export pipeline is needed.

### Consequences
- Positive: Fast load, offline reliability, `0` external asset/font network requests, full programmatic control over every unit's LED, halo, fan RPM, and vibration micro-displacement.
- Negative: Less photorealistic than full OEM Vertiv/NVIDIA CAD meshes from SimReady Central.

### Revisit Conditions
Revisit when targeting full data-center floor digital twins or Isaac Sim / Omniverse interoperability.
