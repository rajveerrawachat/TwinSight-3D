# ROADMAP

## Project Milestones

| Milestone | Objective | Status | Target |
|---|---|---|---|
| M1 | APCS v1.0 context scaffold & implementation plan approval | Completed | 2026-12-28 |
| M2 | Synthetic 50-clip dataset, `vision_pipeline.py`, `eval_detector.py` & benchmark plots | Completed | 2026-12-28 |
| M3 | `telemetry_sim.py`, optional `esp32_bridge.py`, FastAPI server & `pytest` suite | Completed | 2026-12-28 |
| M4 | React 19 + Vite + R3F v9 + Drei v10 + Recharts interactive frontend | Completed | 2026-12-28 |
| M5 | End-to-end live verification & README/APCS metric sync | Completed | 2026-12-28 |
| M6 | Manual 60 s demo recording, optional real ESP32 serial & HFR/hardware validation | Future | TBD |

## Current Priorities

### High Priority
- Record `artifacts/demo_60s.mp4` (backup on laptop + phone) using OBS or Windows Game Bar (`Win+Alt+R`).

### Medium Priority
- Validate LED/vibration detection on real smartphone/server-rack webcam footage under varied seminar-room lighting.

### Low Priority
- Initialize Git repository & optional CI workflow (`pytest` + `npm run build`).
- Optional USD-to-GLB asset pipeline if integrating NVIDIA SimReady / Vertiv rack meshes from Hugging Face (`ADR-008`).

## Completed

- Inspected `guide_p2_twinsight3d.md`, evaluated NVIDIA SimReady OpenUSD assets on Hugging Face (`ADR-008`), and applied APCS v1.0 docs.
- Implemented `vision_pipeline.py` (fixed `2f` frame-diff bias, `2.5 s` blackout threshold, recent `1.0 s` lit-frame HSV color priority, reference-stabilized signed-centroid Hann-FFT), `make_synth_videos.py`, `telemetry_sim.py`, `esp32_bridge.py`, `main.py` (`asyncio.Queue` WS fan-out), and `eval_detector.py`.
- Verified `13/13` `pytest` tests and benchmark results (`Macro-F1 0.9807`, `FFT MAE 0.0027 Hz`, `119.1 FPS` concurrent / `144.8 FPS` standalone, `2010 ms` stale transition).
- Built and verified React 19.3.1 + R3F 9.8.2 + Drei 10.7.9 + Recharts 3.11.3 frontend (`vite build` + live end-to-end browser verification).
- Synced `README.md`, `DECISIONS.md`, `PROJECT.md`, `ARCHITECTURE.md`, and `docs/api/telemetry-api.md`.

## In Progress

- None (v0.1.0 implementation complete).

## Blocked

- None.

## Future Considerations

- Real rack rail hardware integration (Ogawa Lab).
- HFR / event-camera frame producer swap to scale FFT monitoring beyond `15 Hz` into kHz regimes (Ishii / Shimasaki Lab).
- Real-world LED dataset capture under varied seminar-room and server-room lighting.
- Multi-rack view and recording/playback scrubber (4D time-series replay).
