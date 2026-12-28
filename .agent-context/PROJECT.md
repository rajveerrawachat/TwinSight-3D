# PROJECT

## Project Identity

- Name: TwinSight-3D
- Version: 0.1.0 (pre-implementation scaffold)
- Description: Browser-based 3D Digital Twin for server-rack monitoring rail systems using OpenCV vision analysis (HSV LED blink-state classification + Hann-windowed vibration FFT), FastAPI WebSocket telemetry fusion, and React 19 + React Three Fiber v9 + Recharts visualization.
- Category: Research Prototype / Interactive 3D Digital Twin & Embedded Vision Pipeline
- Development Stage: Local Prototype Verified (v0.1.0)
- Repository: https://github.com/rajveerrawachat/TwinSight-3D

## Vision

Deliver a reliable, laptop-only live demonstration of a 3D/4D Digital Twin for monitoring server racks and industrial testbeds — bridging low-level vision/sensor streams with intuitive spatial fault localization via a virtual motorized inspection rail. Designed for Hiroshima University faculty demonstrations referencing Ogawa (rack monitoring rail digital twins), Ishii/Shimasaki (4D digital twins & camera-based vibration monitoring), Raut (embedded vision/HFR testbeds), and Kurita (CG simulators & real-time telemetry interfaces).

## Problem Statement

1. **Manual inspection does not scale:** Operators must physically inspect rows of server racks or machinery for abnormal blinking LEDs, mechanical vibration, or overheating.
2. **Raw telemetry lacks spatial context:** Flat logs (e.g. `unit_07: anomaly=0.92`) force humans to mentally map alerts to physical rack positions. A browser-based 3D Digital Twin places each unit spatially and slides a virtual inspection camera smoothly to active faults alongside live waveforms and honest staleness indicators.

## Objectives

### Primary Objectives
- Build an interactive browser 3D rack twin (`U01`–`U08`) with emissive status LEDs and a frame-rate-independent exponentially damped motorized inspection rail (`React 19`, `@react-three/fiber@^9`, `@react-three/drei@^10`).
- Implement a real-time OpenCV pipeline at `30 fps` combining HSV LED color/blink-frequency classification, sustained-blackout detection, and Hann-windowed vibration FFT (with honest `15 Hz` Nyquist reporting).
- Stream fused vision + simulated (or optional ESP32) telemetry at `10 Hz` over FastAPI WebSockets with monotonic `seq` gap tracking, explicit `STALE` marking after `2.0 s`, and live `p50`/`p95` E2E latency reporting.
- Validate detection accuracy and signal-processing rigor via a deterministic 50-clip synthetic video benchmark and baseline comparisons (`eval_detector.py` + `pytest`).

### Secondary Objectives
- Provide an optional, disabled-by-default serial JSON bridge (`esp32_bridge.py`) compatible with the existing `Crop-Disease-Detection-System` ESP32 telemetry format.
- Produce presentation-ready artifacts (`eval_results.json`, `confusion_matrix.png`, `fft_plot.png`, and a 60-second backup demo video recorded manually).

## Target Users

- Primary Users: Project owner / presenter demonstrating the prototype to HU faculty labs (Ogawa, Raut, Ishii, Shimasaki, Kurita).
- Secondary Users: Research collaborators or reviewers inspecting the browser demo, evaluation plots, and architecture locally.

## Core Features

| Feature | Description | Priority | Status |
|---|---|---|---|
| Synthetic Video Generator | Deterministic 50 labeled MP4 clips (`NORMAL`/`WARNING`/`FAULT`) + 24 s `demo_rack.mp4` | High | Completed |
| LED Blink & HSV Classifier | Lit-frame HSV hue + adaptive hysteresis rising-edge blink frequency + sustained blackout detection (`2.5 s`) | High | Completed |
| Vibration Hann-FFT Analyzer | Reference-stabilized signed-centroid DC-removed Hann-FFT (`0.0027 Hz` MAE) with `15 Hz` Nyquist limit | High | Completed |
| Telemetry Fusion & FastAPI WS | Non-blocking daemon vision worker, `asyncio.Queue` `/ws/telemetry` at `10 Hz`, fault injection & drop simulation | High | Completed |
| 3D Rack & Damped Rail Twin | 8-unit rack (`U01`–`U08`), pulsing emissive LEDs, spinning fans, damped rail pod, OrbitControls, click-to-focus | High | Completed |
| Telemetry Charts & KPI Strip | Recharts live Temp, Vibration Peak (Hz), FFT Spectrum (60-pt cap), FPS, `p50`/`p95` latency, drops | High | Completed |
| Alert Replay Log & Demo Bar | Clickable last-30 s alert log + fault/drop/burst/source controls | High | Completed |
| Benchmark & Test Suite | `13/13` `pytest` tests + `eval_detector.py` baseline ablations & Matplotlib plots | High | Completed |
| Optional ESP32 Serial Bridge | Lazy `pyserial` adapter with `--dry-run` parser & bounds validation | Low | Completed (dry-run; hardware TBD) |

## Scope

### In Scope
- 100% software + optional ESP32 serial telemetry adapter.
- Local Windows laptop execution (`localhost:8000` backend, `localhost:5173` frontend).
- Looping synthetic `demo_rack.mp4` default source + optional webcam `0` source with graceful fallback.
- Automated `pytest` verification, synthetic benchmark evaluation, and generated plot artifacts.

### Out of Scope
- Heavy electronics fabrication or physical rail hardware control.
- Blockchain or distributed cloud deployment.
- Production authentication, multi-tenant database storage, or public internet hosting.
- True kHz vibration sensing (explicitly beyond a `30 fps` camera's `15 Hz` Nyquist limit; requires HFR/event camera input).

## Constraints

- **Technical:**
  - React 19 requires `@react-three/fiber@^9` and `@react-three/drei@^10` (v8 crashes with React 19's reconciler).
  - At `30 fps`, alias-free vibration FFT is limited to `f_Nyquist = 15 Hz` (Nyquist–Shannon theorem).
  - OpenCV `VideoCapture.read()` must never block FastAPI's `asyncio` event loop.
  - Keep core `.venv` free of optional hardware packages (`pyserial`, `paho-mqtt`) unless explicitly requested.
- **Financial:** Zero paid cloud/API dependencies; runs fully locally on existing laptop hardware.
- **Infrastructure:** Local Windows PowerShell environment (Python `3.12.6`, Node `v22.20.0`, npm `11.3.0`, pnpm `10.8.1`).
- **Compatibility:** Must work offline in seminar rooms using `demo_rack.mp4` fallback even if webcam lighting fails or USB hardware is unplugged.

## Success Criteria

1. All planned `pytest` tests (`test_vision.py`, `test_ws_schema.py`) pass with 0 failures.
2. `eval_detector.py` processes all 50 labeled clips, writes `eval_results.json`, `confusion_matrix.png`, and `fft_plot.png`, with the proposed HSV/blink/Hann-FFT pipeline outperforming naive RGB and unwindowed/frame-diff baselines.
3. Stale-state transition triggers explicitly at `2.0 s ± 0.1 s` when a unit's packets stop (never silently faking `GREEN/OK`).
4. Frontend builds cleanly (`npm run build`) with zero React 19/R3F/Recharts errors, renders the 3D rack and charts live, and demonstrates smooth rail glide on fault injection.
5. Exact `eval_detector.py` metrics (Macro-F1, FFT MAE, CPU FPS, `p95` latency) are reported honestly with zero fabricated figures.

## Current Status

- Current Milestone: M5 — Completed (local prototype verified; manual 60 s backup video recording optional)
- Completed: APCS v1.0 governance; backend CV/FFT pipeline; 50-clip synthetic dataset + `demo_rack.mp4`; `eval_detector.py` benchmarks (`Macro-F1: 0.9807`, `FFT MAE: 0.0027 Hz`, `119.1 FPS` concurrent / `144.8 FPS` standalone, `2010 ms` stale transition); `13/13` `pytest` tests; React 19 + R3F v9 + Drei v10 + Recharts frontend (`vite build` green); live end-to-end browser verification; `docs/api/telemetry-api.md` and `ADR-001`–`ADR-008` sync.
- In Progress: Optional manual `artifacts/demo_60s.mp4` recording and physical webcam/ESP32 trials.
- Blockers: None.
