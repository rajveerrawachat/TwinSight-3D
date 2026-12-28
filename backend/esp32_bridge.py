"""Optional ESP32 serial JSON-line bridge for TwinSight-3D.

Matches the `Crop-Disease-Detection-System` format:
    {"unit_id": "U01", "temp_c": 29.4, "humidity": 52.0}

`pyserial` is imported lazily so the default laptop-only environment stays clean.
Uses strict `json.loads` and numeric bounds validation (never `eval`).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from backend.telemetry_sim import TelemetrySimulator
from backend.vision_pipeline import UNIT_IDS


def parse_serial_line(line: str) -> dict[str, Any] | None:
    """Parse and validate one newline-delimited JSON line from an ESP32."""
    raw = line.strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None

    uid = data.get("unit_id")
    if not isinstance(uid, str) or uid not in UNIT_IDS:
        return None

    parsed: dict[str, Any] = {"unit_id": uid}
    if "temp_c" in data:
        try:
            temp = float(data["temp_c"])
        except (TypeError, ValueError):
            return None
        if not -20.0 <= temp <= 125.0:
            return None
        parsed["temp_c"] = temp

    if "humidity" in data:
        try:
            hum = float(data["humidity"])
        except (TypeError, ValueError):
            return None
        if not 0.0 <= hum <= 100.0:
            return None
        parsed["humidity"] = hum

    if "power_w" in data:
        try:
            pwr = float(data["power_w"])
        except (TypeError, ValueError):
            return None
        if not 0.0 <= pwr <= 2000.0:
            return None
        parsed["power_w"] = pwr

    return parsed if len(parsed) > 1 else None


def run_serial_bridge(port: str, baud: int, sim: TelemetrySimulator) -> None:
    """Read serial JSON lines and merge validated samples into TelemetrySimulator."""
    try:
        import serial  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Optional dependency `pyserial` is not installed. "
            "Install with: pip install pyserial"
        ) from exc

    with serial.Serial(port, baudrate=baud, timeout=1.0) as ser:
        while True:
            raw = ser.readline().decode("utf-8", errors="ignore")
            sample = parse_serial_line(raw)
            if sample is not None:
                sim.merge_external_sample(sample)


def main() -> None:
    parser = argparse.ArgumentParser(description="Optional ESP32 serial bridge for TwinSight-3D")
    parser.add_argument("--port", default="COM3", help="Serial port (e.g., COM3)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate")
    parser.add_argument("--dry-run", action="store_true", help="Parse JSON lines from stdin")
    args = parser.parse_args()

    sim = TelemetrySimulator()
    if args.dry_run:
        for line in sys.stdin:
            sample = parse_serial_line(line)
            if sample is not None:
                sim.merge_external_sample(sample)
                print(f"OK: {sample}")
            else:
                print(f"SKIP: {line.strip()}")
        return

    run_serial_bridge(args.port, args.baud, sim)


if __name__ == "__main__":
    main()
