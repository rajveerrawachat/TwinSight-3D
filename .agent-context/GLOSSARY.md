# GLOSSARY

| Term | Definition | Context |
|---|---|---|
| APCS | Agentic Project Context Standard (v1.0) — standardized directory layout and markdown documents governing AI coding agents. | Repository governance |
| Digital Twin | Virtual 3D representation mirroring the layout, state, and telemetry of a physical system (here, an 8-unit server rack and inspection rail). | System goal / Ogawa Lab |
| 4D Digital Twin | 3D spatial twin combined with continuous time-series state/vibration evolution (`3D + time`). | Ishii & Shimasaki Lab |
| Inspection Rail | Motorized vertical rail carrying a virtual (or physical) camera pod sliding smoothly to inspect alerted rack units. | `RackScene.jsx` |
| ROI | Region of Interest — fixed `(x, y, w, h)` sub-rectangle cropped from a video frame around a unit's LED, reference bezel, or vibration marker. | `vision_pipeline.py` |
| HSV | Hue-Saturation-Value color space used in OpenCV (`H ∈ [0, 179]`, `S, V ∈ [0, 255]`) to classify LED colors more robustly than fixed RGB under lighting drift. | LED classification |
| Adaptive Schmitt Hysteresis | Dual-threshold transition rule (`tau ± 0.15 * contrast`) on rolling brightness to count blink edges without noise double-triggering. | Blink frequency detection |
| Blink Frequency (`f_blink`) | Rising-edge transition rate (Hz) of an LED's brightness waveform; classifies `NORMAL` (`<= 0.5 Hz`), `WARNING` (`0.5–2.0 Hz`), or `FAULT` (`> 2.0 Hz`). | LED anomaly rules |
| Sustained Blackout | LED remaining dark for `>= 1.0 s` while telemetry shows `power_w > 50 W` (distinguished from brief partial occlusion `< 1.0 s`). | Fault classification |
| Hann Window | Tapered window `0.5 * (1 - cos(2πn / (N - 1)))` applied before FFT to suppress spectral leakage on non-periodic / off-bin frequencies. | `detect_fft_peak` |
| FFT / `rfft` | Fast Fourier Transform (real-valued input) mapping a time-domain buffer (`N = 128` frames) into frequency magnitude bins. | Vibration analysis |
| Nyquist Frequency (`f_Nyquist`) | Maximum alias-free observable frequency `f_s / 2`; equals `15.0 Hz` at `f_s = 30 fps`. | Scientific limit |
| Rectification `2f` Bias | Artifact caused by taking `|frame_t - frame_{t-1}|` on sinusoidal motion, doubling the apparent spectral peak from `f` to `2f`. | Signal-processing baseline (`ADR-003`) |
| Reference-Stabilized Centroid | Intensity-weighted marker centroid minus a static rack-bezel reference centroid, canceling global camera shake. | Vibration tracking |
| `STALE` | Explicit unit status (rendered cyan) when no packet for that unit arrives within `2.0 s` — never silently faked as `NORMAL`. | Packet-drop safeguard |
| `seq` Gap | Jump `seq > prev_seq + 1` in the monotonically increasing WebSocket sequence counter, incrementing `droppedCount`. | Telemetry integrity |
| `p50` / `p95` E2E Latency | Median / 95th-percentile elapsed milliseconds (`Date.now() - t_capture_ms`) from Python frame capture to React receipt. | Live performance KPI |
| R3F | React Three Fiber — React renderer for Three.js (`v9` required for React 19). | Frontend 3D stack |
| HFR | High-Frame-Rate camera (hundreds to thousands of fps) enabling kHz industrial vibration monitoring via the same FFT pipeline. | Future scaling path |
| Macro-F1 | Unweighted mean of F1 scores across `NORMAL`, `WARNING`, and `FAULT` classes. | `eval_detector.py` metric |
| MAE | Mean Absolute Error (`mean(|f_est - f_true|)` in Hz) evaluating FFT frequency estimation accuracy. | `eval_detector.py` metric |
| ADR | Architectural Decision Record documenting context, options, trade-offs, and revisit criteria. | `.agent-context/DECISIONS.md` |
