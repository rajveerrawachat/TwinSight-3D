# TwinSight-3D

Browser-based **3D Digital Twin** for server-rack monitoring rails, combining real-time OpenCV LED blink/color classification and Hann-windowed vibration FFT analysis, simulated (plus optional ESP32) sensor telemetry over FastAPI WebSockets, and an interactive **React 19 + React Three Fiber v9 + Drei v10 + Recharts** dashboard.

> **Status:** Implemented & verified locally (APCS v1.0 governed). See [`docs/api/telemetry-api.md`](docs/api/telemetry-api.md) and `.agent-context/` for canonical docs.

## Architecture

```mermaid
flowchart LR
    VID["demo_rack.mp4 (looping 30 fps)"] --> WK["Daemon Vision Worker\n(OpenCV HSV + Blink + Hann-FFT)"]
    CAM["Webcam 0 (optional)"] -.-> WK
    ESP["ESP32 Serial JSON (optional)"] -.-> SIM["TelemetrySimulator\n(Fault / Drop / Burst Overrides)"]
    WK --> SIM
    SIM --> WS["FastAPI WS /ws/telemetry\n(10 Hz, asyncio.Queue fan-out)"]
    WS --> UI["React 19 + R3F v9 + Recharts\n(3D Rack, Damped Rail, Charts, Log)"]
```

- **Reference specification:** [`guide_p2_twinsight3d.md`](guide_p2_twinsight3d.md) (preserved untouched)
- **3D asset note (`ADR-008`):** Evaluated NVIDIA SimReady assets (`nvidia/simready-assets` on Hugging Face). Because SimReady distributes heavy OpenUSD/MDL physics packs for Isaac Sim/Omniverse rather than lightweight web GLBs, this v0.1 demo uses procedural PBR Three.js meshes with offline `CanvasTexture` decals (`0` CDN/network requests).

## Scientific Scope (Nyquist–Shannon Limit)

At camera rate `f_s = 30 fps`, the alias-free observable vibration ceiling is:

`f_Nyquist = f_s / 2 = 15.0 Hz`

This prototype uses **reference-stabilized signed-centroid displacement** (relative to a static rack-bezel fiducial dot) with DC removal, Hann windowing, and log-parabolic sub-bin peak interpolation (`ADR-003`) — avoiding the `2f` harmonic rectification and aliasing caused by `|frame_t - frame_{t-1}|`. Swapping the frame producer to an HFR/event camera stream scales the same FFT/tracking stage to kHz industrial vibration monitoring.

## Verified Benchmark Results (Executed Runs)

Measured on `50` deterministic labeled synthetic clips (`7,500` frames, `640×480 @ 30 fps`, lighting drift, noise, camera shake, and brief `0.4 s` occlusions) via `python -m backend.eval_detector`:

| Metric | Baseline | Proposed Pipeline |
|---|---|---|
| **Classification Macro-F1** (`NORMAL`/`WARNING`/`FAULT`) | `0.3947` (Fixed RGB threshold) | **`0.9807`** (HSV + hysteresis blink + Hann-FFT + blackout guard) |
| **Classification Accuracy** | `0.5000` | **`0.9800`** |
| **Normal False-Alarm Rate** | `0.0000` (100% miss on vib/blackout) | **`0.0500`** (`1/20`: brief occlusion overlapping slow heartbeat) |
| **FFT MAE (`2–12 Hz`, `n=12`)** | `3.5987 Hz` (frame-diff `\|dI\|`, `2f` bias) / `0.0519 Hz` (unwindowed centroid) | **`0.0027 Hz`** (DC-removed Hann centroid + log-parabolic sub-bin) |
| **CPU Pipeline Throughput** | — | **`119.1 FPS`** (~4.0× real time at `30 fps`, during concurrent servers; `144.8 FPS` standalone) |
| **Stale Recovery Check (`2.0 s ± 0.1 s`)** | Silent hold | **`2010 ms`** explicit `STALE` transition |

Generated artifacts:
- [`artifacts/eval_results.json`](artifacts/eval_results.json)
- [`artifacts/confusion_matrix.png`](artifacts/confusion_matrix.png)
- [`artifacts/fft_plot.png`](artifacts/fft_plot.png)

## React 19 Compatibility

Resolved frontend versions: `react 19.3.1`, `@react-three/fiber 9.8.2`, `@react-three/drei 10.7.9`, `recharts 3.11.3`, `three ^0.172.0` (`@react-three/fiber@^9` is required for React 19).

## Local Setup & Run (Windows PowerShell)

All commands run from `e:\hiroshima-projects\twinsight\`:

### 1. Backend Environment & Tests
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m backend.make_synth_videos
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m backend.eval_detector --labels backend\data\labels.csv --out artifacts\
```

### 2. Frontend Install & Build
```powershell
cd e:\hiroshima-projects\twinsight\frontend
npm install
npm run build
```

### 3. Run Live Demo (Two Terminals)
Terminal 1 (Backend, `127.0.0.1:8000`):
```powershell
cd e:\hiroshima-projects\twinsight
.\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000
```
Terminal 2 (Frontend, `127.0.0.1:5173`):
```powershell
cd e:\hiroshima-projects\twinsight\frontend
npm run dev
```
Open `http://127.0.0.1:5173/` and test **Inject Fault (U06)**, **Simulate Drop (U02)**, **Burst Drop (5 pkts)**, and **Clear All**.

### 4. Optional ESP32 Serial Bridge
`backend/esp32_bridge.py` parses newline-delimited JSON (`{"unit_id":"U01","temp_c":29.4,"humidity":52}`) with lazy `pyserial` import and strict bounds validation:
```powershell
echo '{"unit_id":"U01","temp_c":29.4,"humidity":52}' | .\.venv\Scripts\python.exe -m backend.esp32_bridge --dry-run
```
For physical USB serial hardware, install `pyserial` separately (`pip install pyserial`).

## APCS v1.0 Project Context

| Document | Purpose |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Canonical agent operating instructions & Definition of Done |
| [`CLAUDE.md`](CLAUDE.md) | Claude Code adapter |
| [`.agent-context/PROJECT.md`](.agent-context/PROJECT.md) | Scope, features, constraints, and status |
| [`.agent-context/DESIGN.md`](.agent-context/DESIGN.md) | Dark telemetry UI tokens, states, accessibility |
| [`.agent-context/ARCHITECTURE.md`](.agent-context/ARCHITECTURE.md) | Architecture diagram, components, constraints |
| [`.agent-context/CONVENTIONS.md`](.agent-context/CONVENTIONS.md) | Naming, formatting, testing, and dependencies |
| [`.agent-context/ROADMAP.md`](.agent-context/ROADMAP.md) | Milestones and future work |
| [`.agent-context/DECISIONS.md`](.agent-context/DECISIONS.md) | Accepted ADRs (`ADR-001`–`ADR-008`) |
| [`.agent-context/GLOSSARY.md`](.agent-context/GLOSSARY.md) | Domain and signal-processing terminology |
| [`.agent-context/SECURITY.md`](.agent-context/SECURITY.md) | Local-only defaults, CORS, validation, agent safety |
| [`docs/api/telemetry-api.md`](docs/api/telemetry-api.md) | REST & `/ws/telemetry` contract |

## 1-Minute Faculty Pitch Notes

- **Assoc. Prof. Kohichi Ogawa (Rack Monitoring Rails):** *"I built `TwinSight-3D` around browser-based 3D simulation of an 8-unit server rack and motorized inspection rail using React Three Fiber v9, FastAPI WebSockets, and OpenCV HSV/FFT — achieving 0.9807 Macro-F1 and explicit `STALE` timeout handling (`2010 ms`) rather than silently masking drops."*
- **Dr. Sushil Raut / Prof. Idaku Ishii / Assoc. Prof. Kohei Shimasaki (HFR / Digital Monozukuri):** *"This prototype runs the 30 fps OpenCV + reference-stabilized Hann-FFT stage (0.0027 Hz MAE up to the 15 Hz Nyquist limit, avoiding frame-diff `2f` aliasing). Swapping only the frame producer to an HFR/event camera scales the same tracking and 3D digital-twin loop to kHz industrial vibration monitoring."*
