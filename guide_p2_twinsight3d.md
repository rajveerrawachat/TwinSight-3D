# P2. `TwinSight-3D` — Complete Ground-Up Explanation & Step-by-Step Build Guide

**Target HU Faculty:** **#2 Dr. Sushil Raut** (*5 days of your schedule!*), **#19 Assoc. Prof. Kohichi Ogawa**, **#7 Prof. Idaku Ishii & #8 Assoc. Prof. Kohei Shimasaki** (*Jan 18 Digital Monozukuri!*), **#20 Prof. Yuichi Kurita**  
**Aligned Verified Papers:**
- Ogawa (*IEEE ICCT-Pacific 2026*, `10.1109/ICCT-Pacific69083.2026.11518694`): *A Digital Twin for Rack Monitoring Rail Systems Using Browser-Based 3D Simulation*.
- Ogawa (*ICCE-Taiwan 2025*, `10.1109/ICCE-Taiwan66881.2025.11208104`): *Design and Development of a Full-Rack Monitoring Rail System for Servers and Network Devices*.
- Ishii, Shimasaki et al. (`sensing.hiroshima-u.ac.jp`, *Applied Sciences* 2025, *Sensors* 2026): **4D (3D + time) digital twins** & camera-based vibration/health monitoring of industrial equipment.
- Raut et al.: embedded vision, HFR imaging, smart monitoring testbeds.
- Kurita et al. (*IEEE Access* Jun 2026): CG simulators & real-time telemetry interfaces.

**Extends Your Verified Existing Work:** `portfoliov1` (**React 19 + Vite + Three.js + React Three Fiber**) + `Crop-Disease-Detection-System` (**Python + OpenCV/CV + ESP32 `sensors.py` / `firmware/`**) + `F1-Visualizer` (real-time telemetry plotting).  
**Exclusions Honored:** 100% software + optional ESP32 telemetry — **zero heavy electronics, zero blockchain**.  
**Estimated Build Time:** 7–8 days for a jaw-dropping, laptop-only live demo.

---

## PART A — Ground-Up Explanation (Every Single Concept)

### 1. What Problem Does It Solve?
In server rooms, smart factories, and agriculture testbeds, operators face two problems:
1. **Manual inspection doesn't scale:** Someone has to physically walk down rows of server racks or machinery checking blinking LEDs, abnormal vibrations, and temperature spikes.
2. **Raw telemetry numbers lack spatial context:** A CSV log saying `unit_07: anomaly=0.92` forces a human to mentally locate Unit 07. A **Digital Twin** mirrors the physical layout **in 3D** inside a normal web browser — and when a camera/sensor detects a fault, the virtual **inspection rail camera** smoothly slides right to that unit, highlights it, and shows the live waveform!

### 2. Core Concepts Explained From Zero

#### Concept 1: Browser 3D Digital Twin (Three.js + React Three Fiber v9)
- **Scene Graph:** A 3D tree of meshes — Rack Frame → 8 Server Units (U1–U8), each with 2–3 tiny emissive LED indicators → a **motorized inspection rail** carrying a virtual camera pod positioned at height \(y(t)\).
- **Smooth Camera/Rail Interpolation (First-Order Damping / Lerp):**
  Instead of snapping abruptly when a fault jumps from U2 to U7, update every frame inside `useFrame((_, delta) => ...)`:
  \[
  y \leftarrow y + (y_{\text{target}} - y)\cdot\left(1 - e^{-k \cdot \Delta t}\right)
  \]
  Using `1 - Math.exp(-k * delta)` (frame-rate independent exponential smoothing, e.g., \(k = 6\)) keeps motion identical on 60 Hz and 144 Hz laptops!
- **React 19 Compatibility Rule (CRITICAL):** Because your `portfoliov1` uses **React 19**, you **MUST install `@react-three/fiber@9`** (NOT v8, which crashes with React 19's reconciler!) paired with a current **`@react-three/drei` (v10+)**.

#### Concept 2: Real-Time Vision — LED Blink-State Detection (OpenCV)
Given a video frame (from a laptop webcam or prerecorded MP4 clip at `fps` frames/sec, e.g. `30 fps`):
1. **Region of Interest (ROI) Grid:** Crop small rectangular patches \((x_i, y_i, w_i, h_i)\) over each LED (or synthetic blinking indicator on your second screen/phone during live demos!).
2. **HSV Color & Brightness Intensity:** Convert each ROI from BGR → HSV (`cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)`):
   - Measure **Value (brightness) mean** \(b_i(t) \in [0, 255]\) for blink transitions.
   - Measure **Hue fraction** (green = healthy, amber = warning, red = fault) for LED color state!
3. **Adaptive Threshold + Rising-Edge Counting:**
   - Compute moving median/mean over the last \(N\) samples (e.g., `60` frames = `2.0 s`), threshold at \(\tau = \frac{b_{\max} + b_{\min}}{2}\) (with minimum contrast guard `b_max - b_min > 25` so constant-ON and constant-OFF don't trigger noise!).
   - Count rising edges (`0 → 1`) over the sliding window \(W\) seconds → **blink frequency** \(f_{\text{blink}} = \frac{\text{edges}}{W}\text{ Hz}\).
   - **Rule classification (deterministic & explainable):**
     - `NORMAL`: Green steady or slow heartbeat (`<= 0.5 Hz`).
     - `WARNING`: Amber or medium blink (`0.5–2.0 Hz`).
     - `FAULT`: Red or rapid fault blink (`> 2.0 Hz`) OR unexpected blackout (all LEDs dark while telemetry shows power ON!).

#### Concept 3: Vibration / Flicker Frequency via Hann-Windowed FFT (Honest Nyquist Limits!)
To mirror **Ishii/Shimasaki's** camera-based vibration analysis at student-laptop scale:
1. Take a grayscale ROI patch around a vibrating target (or phone buzzing / oscillating synthetic video clip!).
2. Track frame-to-frame centroid shift \(x(t), y(t)\) (or mean frame-difference magnitude `np.mean(np.abs(frame_t - frame_{t-1}))`).
3. Maintain a circular buffer of length \(N\) (e.g., `N = 128` frames at `30 fps` ≈ `4.27 s`).
4. **Remove DC offset & apply a Hann window** (prevents spectral leakage!):
   \[
   \tilde{s}[n] = (s[n] - \bar{s}) \cdot w_{\text{Hann}}[n], \quad w_{\text{Hann}}[n] = 0.5\left(1 - \cos\frac{2\pi n}{N-1}\right)
   \]
5. **Compute real FFT:** `freqs = np.fft.rfftfreq(N, d=1.0/fps)`, `mag = np.abs(np.fft.rfft(s_win))`.
6. **Peak frequency:** `f_peak = freqs[np.argmax(mag[1:]) + 1]` (skip bin 0!).
7. **⚠ Crucial Scientific Honesty (Nyquist–Shannon Theorem):**
   At camera rate \(f_s = 30\text{ fps}\), the maximum observable frequency without aliasing is:
   \[
   f_{\text{Nyquist}} = \frac{f_s}{2} = 15\text{ Hz}
   \]
   State clearly in your README & pitch: *"This prototype demonstrates the 30–60 fps software pipeline & 3D digital-twin loop up to 15–30 Hz — swapping the frame producer to an HFR/event camera stream scales the exact same FFT/tracking stage to kHz industrial vibration (Ishii/Shimasaki Lab)."* Professors **love** that rigor!

#### Concept 4: Telemetry Fusion + Packet-Drop Handling (FastAPI WebSocket)
A real-time WebSocket (`/ws/telemetry`, emitting at `10 Hz`!) fuses **CV output** + **ESP32/simulated sensor telemetry** (`temp_c`, `humidity`, `power_w`).
- **Staleness / Packet-Drop Safeguard:** Track `seq` (monotonically increasing integer) and `last_seen_ts` per unit. If a packet drops (`seq` gap detected), increment `dropped_packets` counter and **hold last valid state marked `STALE` after `2.0 s`** (turning the unit's rim cyan/dashed in 3D instead of silently faking "GREEN/OK"!).
- **End-to-End Latency Measurement:** Stamp `t_capture_ms` when the Python CV worker reads a frame; the React client logs `Date.now() - msg.t_capture_ms` (moving average & p95) on screen!

---

### 3. Complete Folder Structure & WebSocket JSON Schema

```text
TwinSight-3D/
├── README.md                  # Arch diagram, Nyquist note, precision/recall & latency table
├── backend/
│   ├── requirements.txt       # fastapi, uvicorn[standard], websockets, opencv-python, numpy, scipy
│   ├── main.py                # FastAPI server + /ws/telemetry + /api/health + /api/fault-inject
│   ├── vision_pipeline.py     # ROI HSV LED classifier + optical-flow/diff Hann-FFT analyzer
│   ├── telemetry_sim.py       # Synthetic multi-unit ESP32/MQTT-style stream + fault injector
│   ├── esp32_bridge.py        # Optional serial/MQTT adapter (reuses Crop-Disease ESP32 format!)
│   ├── make_synth_videos.py   # Generates 50 labeled normal/warn/fault MP4 test clips!
│   └── eval_detector.py       # Benchmarks precision, recall, F1, false-alarm rate & FPS
├── frontend/
│   ├── package.json           # react 19, three, @react-three/fiber@9, @react-three/drei, recharts
│   ├── vite.config.js
│   └── src/
│       ├── main.jsx
│       ├── App.jsx            # Layout: 3D canvas + HUD + alert log + latency badge
│       ├── hooks/useTelemetry.js  # Reconnecting WebSocket + staleness + latency p95
│       ├── components/
│       │   ├── RackScene.jsx  # R3F 3D rack (8 units, emissive LEDs, damped camera rail)
│       │   ├── ChartsPanel.jsx# Recharts live temp/vibration FFT spectrum + drop counter
│       │   └── ReplayLog.jsx  # Last 30s fault event log + click-to-focus unit
├── tests/
│   ├── test_vision.py         # Verifies synthetic 1Hz/4Hz blink & 5Hz sine FFT accuracy
│   └── test_ws_schema.py      # Verifies JSON schema & seq-gap detection
└── artifacts/                 # eval_results.json, fft_plot.png, confusion_matrix.png, demo_60s.mp4
```

#### Exact WebSocket Telemetry Payload (`10 Hz`)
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
      "stale": false,
      "anomaly_reason": "Rapid red blink (>2 Hz) + vibration peak 6.4 Hz"
    }
  ],
  "active_alert_unit": "U03",
  "rail_target_slot": 3
}
```

---

### 4. Exact Evaluation Metrics & Baselines
Your `eval_detector.py` generates **50 deterministic labeled video clips** via `make_synth_videos.py` (20 `NORMAL`, 15 `WARNING`, 15 `FAULT` — including **brightness jitter, slight camera shake, and partial occlusion!**):

| Metric | Definition | Baseline Comparison |
| :--- | :--- | :--- |
| **Classification Precision / Recall / Macro-F1** | Per-class (`NORMAL`/`WARNING`/`FAULT`) on 50 clips | Simple RGB brightness threshold vs. **HSV + adaptive contrast + blink-Hz** |
| **FFT Frequency Error (MAE, Hz)** | `mean(|f_est - f_true|)` for 2–12 Hz oscillations at 30 fps | Raw unwindowed FFT vs. **DC-removed Hann-windowed FFT** |
| **Pipeline Throughput (FPS) & E2E Latency (p50/p95 ms)** | Capture → CV → FastAPI WS → React frame render | Reported honestly on your laptop CPU |
| **Drop/Stale Recovery** | Time to mark unit `STALE` when feed stops (`2.0 s` ± `0.1 s`) | Silent hold (bad) vs. explicit `STALE` state (good) |

---

### 5. Common Failure Modes & Edge Cases
1. **CORS / WebSocket blocked on localhost:** Connect React to `ws://localhost:8000/ws/telemetry` (explicit `localhost`, matching `uvicorn` host `127.0.0.1` / `0.0.0.0`) and add `CORSMiddleware(allow_origins=["http://localhost:5173"])`.
2. **React 19 + R3F v8 crash (`Cannot read properties of undefined (reading 'ReactCurrentOwner')`):** Confirm `"@react-three/fiber": "^9.0.0"` in `frontend/package.json`!
3. **Webcam lighting shifts breaking LED color:** Fixed RGB thresholds fail under warm seminar-room lighting! Use **HSV Hue + normalized saturation**, and keep a **`demo_rack.mp4` fallback source** so your demo works even if a room projector washes out your webcam!
4. **Blocking OpenCV loop freezing FastAPI `asyncio`:** Never run `cv2.VideoCapture.read()` directly inside an `async def` coroutine without offloading (`await asyncio.to_thread(pipeline.step)`) or running it in a dedicated daemon thread writing to a latest-frame snapshot buffer!
5. **Memory leak in Three.js / Recharts:** Cap Recharts FFT/temp history ring buffer to the last `60` points (`arr.slice(-60)`), and reuse Three.js materials/geometries cleanly without creating `new THREE.BoxGeometry()` inside `useFrame`.

---

## PART B — Step-by-Step Build Guide (Windows / PowerShell)

### Step 1: Scaffold Folders & Backend Environment
```powershell
mkdir C:\Users\awach\Desktop\Hiroshima\TwinSight-3D\backend
mkdir C:\Users\awach\Desktop\Hiroshima\TwinSight-3D\tests
mkdir C:\Users\awach\Desktop\Hiroshima\TwinSight-3D\artifacts
cd C:\Users\awach\Desktop\Hiroshima\TwinSight-3D
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install fastapi "uvicorn[standard]" websockets opencv-python numpy scipy pydantic pytest matplotlib
pip freeze > backend\requirements.txt
```
*(Optional for real ESP32 MQTT streaming: `pip install paho-mqtt pyserial`.)*

### Step 2: Scaffold React 19 + Three.js / R3F v9 Frontend
*(Check `node -v` first — Node 20+ recommended.)*
```powershell
cd C:\Users\awach\Desktop\Hiroshima\TwinSight-3D
npm create vite@latest frontend -- --template react
cd frontend
npm install three @react-three/fiber@^9 @react-three/drei@^10 recharts
```
*(Quick check: open `frontend/package.json` and confirm `"react"` is `^19`, `"@react-three/fiber"` is `^9`, and `"@react-three/drei"` is `^10`.)*

### Step 3: Build Synthetic Video Generator (`backend/make_synth_videos.py`)
Generate **50 crisp 5-second `640x480` @ `30 fps` MP4 clips** (`cv2.VideoWriter` with `mp4v` codec) depicting 8 stacked rack LEDs + a tiny oscillating marker dot representing mechanical vibration:
- `NORMAL` (20 clips): green LEDs steady or `0.3 Hz`, vibration `0.5–1.5 Hz` low amplitude + random global lighting drift.
- `WARNING` (15 clips): one unit amber blinking `1.0–1.5 Hz` or vibration `3–5 Hz`.
- `FAULT` (15 clips): one unit red blinking `3.0–5.0 Hz` **OR** sudden blackout **OR** vibration `6–12 Hz` high amplitude + camera jitter!
Save ground-truth metadata to `backend/data/labels.csv` (`clip_path,unit_id,label,blink_hz,vib_hz`).

### Step 4: Build Vision & FFT Pipeline (`backend/vision_pipeline.py`)
Implement class `RackVisionPipeline(rois, fps=30.0)`:
- For each ROI `u`: store `deque(maxlen=60)` of grayscale mean (for blink), `deque(maxlen=128)` of frame-diff mean (for FFT), and latest HSV hue.
- `detect_blink_hz(buf, fps)`: return `0.0` if `max(buf) - min(buf) < 25`, else threshold at midpoint, count rising edges, divide by `len(buf) / fps`.
- `detect_fft_peak(buf, fps)`: subtract `np.mean`, multiply by `np.hanning(len(buf))`, compute `np.abs(np.fft.rfft(...))`, skip index `0`, return `(peak_freq_hz, normalized_energy)`.
- `classify_unit(hue, contrast, blink_hz, vib_hz, temp_c)` → returns `("NORMAL"|"WARNING"|"FAULT", reason)`.
- Provide a clean `step()` method that reads one frame from either `demo_rack.mp4` (looping) or `cv2.VideoCapture(0)` (webcam).

### Step 5: Write `backend/telemetry_sim.py` & `backend/main.py`
- **`telemetry_sim.py`:** Tracks `temp_c` & `power_w` for `U01–U08`, plus `inject_fault(unit_id, fault_type)` (lets you click a button during the live demo to trigger a fault on any unit — *and* pause telemetry on one unit to demonstrate `STALE` detection!).
- **`main.py`:** FastAPI app with:
  - Background daemon thread updating a shared `latest_state` dict at `10 Hz` (non-blocking!).
  - `@app.websocket("/ws/telemetry")`: pushes JSON payload every `100 ms` with monotonically increasing `seq` & `t_capture_ms`.
  - `@app.post("/api/fault-inject/{unit_id}")`: toggles simulated fault or packet drop.
  - `@app.get("/api/health")`: returns source mode, FPS, and uptime.
  - `CORSMiddleware` allowing `http://localhost:5173`.

### Step 6: Build & Run Backend Tests + Evaluation FIRST
```powershell
cd C:\Users\awach\Desktop\Hiroshima\TwinSight-3D
python backend\make_synth_videos.py
pytest -v
python backend\eval_detector.py --labels backend\data\labels.csv --out artifacts\
```
Confirm tests pass:
1. Synthetic `4.0 Hz` blink clip → measured `blink_hz` within `±0.4 Hz`.
2. Synthetic `6.0 Hz` vibration clip (at 30 fps) → Hann-FFT peak within `±0.3 Hz` (and lower MAE than unwindowed FFT!).
3. `eval_detector.py` prints a real confusion matrix + Precision/Recall/Macro-F1 table and saves `artifacts/confusion_matrix.png` & `artifacts/fft_plot.png`.

### Step 7: Build React 19 + R3F v9 Frontend (`frontend/src/`)
1. **`hooks/useTelemetry.js`:** Native `WebSocket("ws://localhost:8000/ws/telemetry")` with auto-reconnect (1.5s backoff), detects `seq` gaps (`droppedCount`), marks any unit `stale=true` if no update within `2000 ms`, computes rolling p50/p95 `Date.now() - t_capture_ms`.
2. **`components/RackScene.jsx`:**
   - Render 1 dark steel rack frame + 8 server blade boxes (`U01–U08`, `slot * 0.55` vertical spacing).
   - Color each unit's LED sphere using `emissive` (`NORMAL`=`#22c55e`, `WARNING`=`#f59e0b`, `FAULT`=`#ef4444`, `STALE`=`#06b6d4`) and gently pulse intensity for blinking units!
   - Render a vertical **inspection rail bar** + **camera pod** sliding to `rail_target_slot` using `useFrame((_, delta) => { ... 1 - Math.exp(-6 * delta) })`.
   - Add `<OrbitControls />` from `@react-three/drei` so professors can spin/zoom the 3D rack live!
3. **`components/ChartsPanel.jsx`:** Two compact Recharts line charts: **Vibration Peak (Hz) / Energy** and **Rack Temperature (°C)** over last 60 samples, plus `FPS`, `p95 Latency (ms)`, and `Dropped Packets` badges.
4. **`components/ReplayLog.jsx`:** Clickable list of last 20 alerts + **"Inject Fault (U06)"** / **"Simulate Drop (U02)"** demo buttons!

### Step 8: Run End-to-End Locally & Record 60-Second MP4
Terminal 1:
```powershell
cd C:\Users\awach\Desktop\Hiroshima\TwinSight-3D
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Terminal 2:
```powershell
cd C:\Users\awach\Desktop\Hiroshima\TwinSight-3D\frontend
npm run dev
```
Open `http://localhost:5173`. Click **Inject Fault (U06)** → watch the 3D rail glide to `U06`, LED pulse red, chart spike, and latency badge update live! Record `artifacts/demo_60s.mp4` (backup on phone + laptop!).

### Step 9: Optional ESP32 Plug-In (Only If Bringing Hardware!)
In `backend/esp32_bridge.py`, read JSON lines from your existing `Crop-Disease-Detection-System` ESP32 serial format (`{"unit_id":"U01","temp_c":29.4,"humidity":52}`) using `pyserial` and merge into `telemetry_sim.py`. **Keep simulated/video mode as default** so the demo never fails if a USB cable is unplugged!

### Step 10: 1-Minute Pitch Scripts
- **For Assoc. Prof. Kohichi Ogawa:** *"I read your 2026 IEEE ICCT-Pacific paper on browser-based 3D digital twins for rack monitoring rails. Using React Three Fiber, FastAPI WebSockets, and OpenCV HSV/FFT, I built `TwinSight-3D` — a working prototype with explicit stale/drop detection and [X] ms p95 latency. I'd love to connect this to your real rail hardware and LED datasets during a 3+1 stay."*
- **For Dr. Sushil Raut / Prof. Ishii / Assoc. Prof. Shimasaki (Jan 18 Digital Monozukuri):** *"I built this 3D/4D browser twin prototype around a 30 fps OpenCV + Hann-FFT pipeline (up to 15 Hz Nyquist) specifically so the same interface scales cleanly to your HFR/event-camera vibration streams for industrial monitoring."*
