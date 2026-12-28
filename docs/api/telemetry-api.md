# TwinSight-3D Telemetry API Contract

Base HTTP URL (local only): `http://127.0.0.1:8000`  
WebSocket URL: `ws://127.0.0.1:8000/ws/telemetry`  
Allowed CORS origins: `http://localhost:5173`, `http://127.0.0.1:5173`

## REST Endpoints

### `GET /api/health`
Returns server health, active video source, vision rate, Nyquist ceiling, and active overrides.

```json
{
  "status": "ok",
  "source": "video_file",
  "source_notice": null,
  "fps": 30.0,
  "uptime_s": 12.34,
  "nyquist_hz": 15.0,
  "stale_timeout_ms": 2000,
  "dropped_units": [],
  "active_faults": {}
}
```

### `POST /api/fault-inject/{unit_id}`
`unit_id` must be `U01`–`U08` (HTTP `404` otherwise).  
Body (optional; defaults to `"red_blink"`):
```json
{ "fault_type": "red_blink | high_vib | overheat | blackout | warning | drop | clear" }
```
`"drop"` toggles withholding `unit_id` from emitted WebSocket payloads so the client marks it `STALE` after `2.0 s`. Invalid `fault_type` returns HTTP `422`.

### `POST /api/fault-clear`
Clears all injected faults, restores all dropped units, clears pending burst skips, and resets simulated temperatures/powers back toward baseline.

### `POST /api/burst-drop`
Body (optional; default `5`, bounded `1..100`):
```json
{ "count": 5 }
```
Advances the canonical sequence number `seq` by `count` on the next broadcast tick to verify client `seq`-gap counting.

### `POST /api/source`
Body:
```json
{ "source": "video_file | webcam" }
```
Attempts to switch the OpenCV producer. If `webcam` (`cv2.VideoCapture(0)`) is unavailable, falls back automatically to `demo_rack.mp4` (`video_file`) and returns a human-readable `notice`.

## WebSocket: `WS /ws/telemetry` (`10 Hz`)

Delivered via per-client `asyncio.Queue` fan-out from the backend's canonical `10 Hz` snapshot ticker.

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
      "blink_hz": 3.6,
      "vib_peak_hz": 6.5,
      "vib_energy": 0.78,
      "temp_c": 68.4,
      "power_w": 312.5,
      "humidity_pct": 44.2,
      "stale": false,
      "anomaly_reason": "Red LED active + Rapid blink (3.6 Hz > 2.0 Hz) + High vibration peak (6.50 Hz)"
    }
  ],
  "active_alert_unit": "U03",
  "rail_target_slot": 3,
  "fft_bins": [
    { "hz": 0.23, "mag": 0.04 }
  ]
}
```

### Status & Edge Semantics
- `status`: `"NORMAL" | "WARNING" | "FAULT"` from backend; client marks `stale: true` (rendered cyan) after `2000 ms` with no update for a given `unit_id`.
- `seq`: monotonically increasing integer; `seq > prev_seq + 1` indicates `seq - prev_seq - 1` dropped packets.
- `fft_bins`: up to `48` normalized non-DC bins spanning `0–15 Hz` (`NYQUIST_HZ = 15.0` at `30 fps`).
