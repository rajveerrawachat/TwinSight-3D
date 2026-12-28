# ARCHITECTURE

## System Overview

`TwinSight-3D` is a decoupled local client-server real-time Digital Twin prototype (**Implemented v0.1.0**). A Python backend captures frames from a looping synthetic MP4 video (`demo_rack.mp4`, default) or optional webcam inside a dedicated daemon thread, runs OpenCV LED blink/HSV classification and Hann-windowed vibration FFT analysis, fuses synthetic (or optional ESP32) sensor telemetry, and broadcasts snapshots at `10 Hz` over FastAPI WebSockets (`asyncio.Queue` fan-out). A React 19 + Vite frontend consumes the stream, detects packet drops and staleness (`> 2.0 s`), renders an interactive 3D rack with a damped inspection rail camera, and plots live waveforms and FFT spectra.

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React `19.3.1`, Vite `6.4.6`, Three.js `^0.172.0`, `@react-three/fiber 9.8.2`, `@react-three/drei 10.7.9`, Recharts `3.11.3`, custom CSS | Interactive 3D Digital Twin, damped rail animation, live charts, HUD & controls |
| Backend | Python `3.12.6`, FastAPI `0.169.1`, `uvicorn 0.58.0`, `websockets 17.4`, `pydantic 2.14.4` | REST control API & non-blocking `10 Hz` `/ws/telemetry` WebSocket stream |
| Computer Vision / DSP | `opencv-python 5.1.0.95`, `numpy 2.5.5`, `scipy 1.18.1` | HSV LED classification, adaptive hysteresis blink-Hz, reference-stabilized Hann-FFT |
| Evaluation & Plots | `matplotlib 3.11.2`, deterministic synthetic MP4 generator | 50-clip benchmark, baseline ablations, confusion matrix & FFT plots |
| Optional Hardware | `pyserial` (not installed in default `.venv`; lazy import) | Optional ESP32 newline-delimited JSON sensor bridge |
| Database | None (in-memory rolling state; CSV/JSON/PNG artifacts on disk) | Lightweight laptop-only prototype |
| Infrastructure | Local Windows PowerShell (`.venv`, Node `v22.20.0`, npm `11.3.0`) | Zero cloud dependencies; offline seminar-room reliability |
| Testing | `pytest`, `httpx` (for FastAPI `TestClient`) | Vision/FFT accuracy tests, REST/WS schema & stale-timer tests |

## High-Level Architecture

```mermaid
flowchart LR
    subgraph Sources["Frame & Sensor Sources (Planned)"]
        VID["demo_rack.mp4 (looping 30 fps)"]
        CAM["Webcam 0 (optional)"]
        ESP["ESP32 Serial JSON (optional)"]
    end

    subgraph Backend["FastAPI Backend (Planned)"]
        WK["Daemon Vision Worker Thread\n(cv2 + RackVisionPipeline)"]
        SIM["TelemetrySimulator\n(temp, power, fault & drop overrides)"]
        LOCK["Lock-Protected Latest Snapshot\n(seq, t_capture_ms)"]
        API["REST: /api/health, /api/source,\n/api/fault-inject/{unit_id},\n/api/fault-clear, /api/burst-drop"]
        WS["WS /ws/telemetry (10 Hz)"]
    end

    subgraph Frontend["React 19 + R3F v9 Frontend (Planned)"]
        HOOK["useTelemetry.js\n(reconnect, seq gap, 2s stale, p50/p95)"]
        R3F["RackScene.jsx\n(U01-U08, pulsing LEDs, damped rail pod)"]
        CH["ChartsPanel.jsx\n(Temp, Vib Peak Hz, FFT Spectrum)"]
        LOG["ReplayLog.jsx\n(last 30s alerts + demo controls)"]
    end

    VID --> WK
    CAM --> WK
    ESP -.-> SIM
    WK --> LOCK
    SIM --> LOCK
    API --> SIM
    API --> WK
    LOCK --> WS
    WS --> HOOK
    HOOK --> R3F
    HOOK --> CH
    HOOK --> LOG
    LOG --> API
```

## Repository Structure

Current scaffolded APCS v1.0 layout at `e:\hiroshima-projects\twinsight\`:
- `AGENTS.md`, `CLAUDE.md`, `README.md`, `.gitignore` — root governance and entry docs.
- `guide_p2_twinsight3d.md` — original user-supplied project build guide (preserved untouched).
- `.agent-context/` — canonical APCS v1.0 project context documents.
- `.agents/` (`skills/`, `workflows/`, `agents/`) — placeholder for future agent customizations.
- `docs/` (`api/`, `specifications/`, `research/`, `guides/`, `references/`) — supplemental technical docs.
- `src/` — APCS standard source directory (see `ADR-001` in `DECISIONS.md` regarding proposed mapping to `backend/` + `frontend/` to match `guide_p2_twinsight3d.md`).
- `tests/` — planned `pytest` suites (`test_vision.py`, `test_ws_schema.py`).
- `scripts/` — reserved for helper automation scripts.
- `.github/` (`workflows/`, `ISSUE_TEMPLATE/`) — placeholder for CI and issue templates.

Planned application directories (pending plan approval):
- `backend/` — `main.py`, `vision_pipeline.py`, `telemetry_sim.py`, `esp32_bridge.py`, `make_synth_videos.py`, `eval_detector.py`, `requirements.txt`, `data/`.
- `frontend/` — Vite + React 19 + R3F v9 + Drei v10 + Recharts app.
- `artifacts/` — `eval_results.json`, `confusion_matrix.png`, `fft_plot.png`, optional manual `demo_60s.mp4`.

## Core Components (Planned)

| Name | Responsibility | Inputs | Outputs | Dependencies |
|---|---|---|---|---|
| `make_synth_videos.py` | Generate 50 labeled `640×480 @ 30 fps` clips + 24 s `demo_rack.mp4` | RNG seed (`42`), `DEFAULT_UNIT_ROIS` | MP4 clips, `backend/data/labels.csv` | `opencv-python`, `numpy` |
| `vision_pipeline.py` | ROI HSV LED classifier, adaptive Schmitt blink-Hz, sustained blackout guard, reference-stabilized signed-centroid Hann-FFT + baseline helpers | Video frame (`BGR`), `fps`, `power_w` | Per-unit CV metrics, status, reason, `fft_bins` | `opencv-python`, `numpy`, `scipy` |
| `telemetry_sim.py` | Synthetic `temp_c`/`power_w`/`humidity_pct`, fault injection, unit-drop & burst-drop controls, optional ESP32 sample merge | Fault/drop API calls, CV state, optional serial JSON | Merged unit telemetry & overrides | Stdlib |
| `esp32_bridge.py` | Optional lazy-import serial JSON-line parser (`--dry-run` supported) | Serial line (`{"unit_id", "temp_c", "humidity"}`) | Normalized dict for `telemetry_sim.py` | Optional `pyserial` |
| `main.py` | FastAPI lifespan daemon worker, CORS, REST controls, `10 Hz` WS broadcast | HTTP requests, video/webcam frames | JSON REST responses, `/ws/telemetry` stream | `fastapi`, `uvicorn`, `websockets`, `pydantic` |
| `eval_detector.py` | 50-clip evaluation, RGB vs. HSV/blink/FFT ablations, frame-diff vs. unwindowed vs. Hann-FFT MAE, CPU FPS, stale-timer check | `labels.csv`, synthetic clips | `eval_results.json`, `confusion_matrix.png`, `fft_plot.png` | `vision_pipeline`, `matplotlib`, `numpy` |
| `useTelemetry.js` | Reconnecting WS client, `seq` gap counter, `2.0 s` stale detector, rolling `p50`/`p95` latency, 60-pt history cap, 30 s alert log | `ws://localhost:8000/ws/telemetry` | Live state & REST action callbacks | Browser `WebSocket` / `fetch`, React |
| `RackScene.jsx` | 3D rack enclosure, 8 clickable units, pulsing emissive LEDs, damped inspection rail pod, `<OrbitControls />` | Unit telemetry, focus slot | Interactive WebGL canvas | `three`, `@react-three/fiber@^9`, `@react-three/drei@^10` |
| `ChartsPanel.jsx` | KPI strip, unit focus pills, Temp/Vib/FFT Recharts panels | History buffer (<= 60 pts), `fft_bins` | Live charts | `recharts` |
| `ReplayLog.jsx` | Fault/drop/burst/clear/source demo bar + clickable last-30 s alert log | Alert history, unit list | REST control calls, unit focus selection | React |

## Data Flow

1. Background daemon thread captures a frame at `30 fps`, records `t_capture_ms` (`int(time.time() * 1000)`), and runs `RackVisionPipeline.step()`.
2. `TelemetrySimulator` merges thermal/power simulation (and any active fault/drop overrides or optional ESP32 samples).
3. Latest snapshot is written under a `threading.Lock`.
4. FastAPI `WS /ws/telemetry` wakes every `100 ms` (`10 Hz`), increments monotonic `seq` (skipping `count` on burst drop), omits any unit with active drop simulation, and pushes JSON.
5. Frontend `useTelemetry.js` validates `seq` continuity (`droppedCount`), updates `lastSeenMs` per unit, marks silent units `stale: true` after `2000 ms`, computes `Math.max(0, Date.now() - msg.t_capture_ms)` for `p50`/`p95` latency, appends to capped 60-point chart history, and logs status transitions.
6. `RackScene.jsx` glides the camera pod smoothly to the target slot inside `useFrame` using `1 - Math.exp(-6 * Math.min(delta, 0.1))`.

## API Contracts (Implemented)

See canonical reference: [`docs/api/telemetry-api.md`](../docs/api/telemetry-api.md).

### REST Endpoints
- `GET /api/health` → `{ status, source, fps, uptime_s, nyquist_hz, dropped_units, active_faults }`
- `POST /api/fault-inject/{unit_id}` → body `{ fault_type?: "red_blink" | "high_vib" | "overheat" | "blackout" | "warning" | "drop" | "clear" }`
- `POST /api/fault-clear` → clears all injected faults and unit drops
- `POST /api/burst-drop` → body `{ count?: 5 }` (injects deterministic `seq` gap)
- `POST /api/source` → body `{ source: "video_file" | "webcam" }` (graceful fallback to `video_file` if webcam unavailable)

### WebSocket: `WS /ws/telemetry` (`10 Hz`)
Base schema from `guide_p2_twinsight3d.md` (proposed optional extensions `humidity_pct` and `fft_bins` tracked in `ADR-007`):
```json
{
  "seq": 1420,
  "t_capture_ms": 1798500000123,
  "source": "video_file",
  "fps": 30.0,
  "units": [
    {
      "unit_id": "U03",
      "slot": 3,
      "status": "FAULT",
      "led_color": "RED",
      "blink_hz": 3.2,
      "vib_peak_hz": 6.4,
      "vib_energy": 0.81,
      "temp_c": 68.4,
      "power_w": 312.5,
      "humidity_pct": 44.2,
      "stale": false,
      "anomaly_reason": "Rapid red blink (>2 Hz) + vibration peak 6.4 Hz"
    }
  ],
  "active_alert_unit": "U03",
  "rail_target_slot": 3,
  "fft_bins": [
    { "hz": 0.23, "mag": 0.04 }
  ]
}
```

## Database Design

Not applicable (`N/A`). State lives in bounded in-memory buffers (`deque` in Python, `60`-point ring buffer in React). Static datasets and evaluation outputs are written to `backend/data/` and `artifacts/`.

## Error Handling

- **Webcam failure:** Log warning and fall back automatically to `demo_rack.mp4`.
- **Packet drop / silent unit:** Never synthesize green values; hold last valid unit state and set `stale: true` after `2.0 s`.
- **WebSocket drop:** Auto-reconnect with `1.5 s` backoff and show explicit connection status.
- **WebGL crash / context loss:** Caught by `SceneErrorBoundary.jsx` so charts and controls stay responsive.
- **Invalid unit ID / fault type:** Return HTTP `400` / `404` / `422` via FastAPI/Pydantic validation.

## Deployment Architecture

Local-only dual-process execution on Windows:
- Backend: `uvicorn backend.main:app --host 127.0.0.1 --port 8000`
- Frontend: `npm run dev` (`http://localhost:5173`)
- Remote/cloud deployment: Out of scope (`TBD` if ever requested).

## Architectural Constraints

1. **React 19 + R3F v9:** `@react-three/fiber` MUST be `^9` and `@react-three/drei` MUST be `^10`.
2. **Nyquist Limit:** `30 fps` input strictly bounds alias-free FFT detection to `0–15 Hz`.
3. **Non-Blocking Loop:** `cv2.VideoCapture.read()` runs strictly off the FastAPI `asyncio` loop.
4. **Bounded Memory:** Fixed `deque(maxlen=...)` in Python, `<= 60` points in Recharts, zero geometry allocation inside `useFrame`.
5. **Localhost Binding:** CORS restricted to `http://localhost:5173` and `http://127.0.0.1:5173`.

## Technical Debt

| Issue | Impact | Priority | Proposed Resolution |
|---|---|---|---|
| Synthetic video vs. real rack rail footage | Domain gap between clean synthetic markers and real lighting/reflections | Medium | Validate on real phone/LED/rack recordings once hardware is available |
| `mp4v` codec browser playback | Some HTML5 players reject `mp4v` | Low | OpenCV reads `mp4v` reliably; transcode manual `demo_60s.mp4` to H.264 if sharing |
| `backend/`+`frontend/` vs. APCS `src/` convention | Root layout diverges slightly from generic APCS template | Low | Accepted in `ADR-001` |
| Starlette `TestClient` `httpx` deprecation warning | Benign test warning in `pytest` output | Low | Monitor upstream `httpx2` migration |
| Three.js chunk size (`1.59 MB` min / `447.6 kB` gzip) | Vite build chunk-size warning (acceptable locally) | Low | Split Three.js via `manualChunks` if deploying remotely |
| Single occlusion + slow-heartbeat edge case (`clip_002_normal.mp4`) | `1/20` normal clips (`5%` FAR) flagged as `WARNING` (`0.857 Hz`) | Low | Consider median inter-edge filter if validating on noisy real video |
| Single-axis `0–15 Hz` ceiling | Cannot measure kHz industrial bearings directly | Informational | Swap frame producer to HFR/event camera stream; FFT stage unchanged |
