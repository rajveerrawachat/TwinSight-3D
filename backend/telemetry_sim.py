"""Simulated multi-unit rack telemetry with fault/drop injection & ESP32 merge hook."""

from __future__ import annotations

import math
import random
import threading
import time
from typing import Any

from backend.vision_pipeline import UNIT_IDS, classify_unit

VALID_FAULT_TYPES = frozenset(
    {"red_blink", "high_vib", "overheat", "blackout", "warning", "drop", "clear"}
)


class TelemetrySimulator:
    """Thread-safe synthetic ESP32-style sensor telemetry and fault/drop controller."""

    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)
        self._lock = threading.Lock()
        self._t0 = time.monotonic()
        self._fault_overrides: dict[str, str] = {}
        self._dropped_units: set[str] = set()
        self._burst_skip_pending = 0
        self._external_samples: dict[str, tuple[float, dict[str, float]]] = {}
        self._temps: dict[str, float] = {uid: 33.0 + i * 0.7 for i, uid in enumerate(UNIT_IDS)}
        self._powers: dict[str, float] = {uid: 175.0 + i * 8.0 for i, uid in enumerate(UNIT_IDS)}
        self._humidity: dict[str, float] = {uid: 44.0 + (i % 3) * 2.1 for i, uid in enumerate(UNIT_IDS)}

    def get_sensor_maps(self) -> tuple[dict[str, float], dict[str, float]]:
        with self._lock:
            return (dict(self._temps), dict(self._powers))

    def inject_fault(self, unit_id: str, fault_type: str = "red_blink") -> dict[str, Any]:
        if unit_id not in UNIT_IDS:
            raise ValueError(f"Unknown unit_id: {unit_id}")
        if fault_type not in VALID_FAULT_TYPES:
            raise ValueError(f"Invalid fault_type: {fault_type}")
        with self._lock:
            if fault_type == "clear":
                self._fault_overrides.pop(unit_id, None)
                self._dropped_units.discard(unit_id)
            elif fault_type == "drop":
                if unit_id in self._dropped_units:
                    self._dropped_units.discard(unit_id)
                else:
                    self._dropped_units.add(unit_id)
            else:
                self._fault_overrides[unit_id] = fault_type
            return self._status_summary_unlocked()

    def clear_all(self) -> dict[str, Any]:
        with self._lock:
            self._fault_overrides.clear()
            self._dropped_units.clear()
            self._burst_skip_pending = 0
            self._temps = {uid: 33.0 + i * 0.7 for i, uid in enumerate(UNIT_IDS)}
            self._powers = {uid: 175.0 + i * 8.0 for i, uid in enumerate(UNIT_IDS)}
            return self._status_summary_unlocked()

    def request_burst_drop(self, count: int = 5) -> int:
        if not 1 <= count <= 100:
            raise ValueError("Burst drop count must be between 1 and 100")
        with self._lock:
            self._burst_skip_pending += count
            return self._burst_skip_pending

    def consume_burst_skip(self) -> int:
        with self._lock:
            skip = self._burst_skip_pending
            self._burst_skip_pending = 0
            return skip

    def merge_external_sample(self, sample: dict[str, Any]) -> None:
        """Merge a validated external ESP32 sample (`unit_id`, `temp_c`, `humidity`)."""
        uid = sample.get("unit_id")
        if uid not in UNIT_IDS:
            raise ValueError(f"Invalid unit_id in external sample: {uid}")
        cleaned: dict[str, float] = {}
        if "temp_c" in sample:
            val = float(sample["temp_c"])
            if not -20.0 <= val <= 125.0:
                raise ValueError("temp_c out of valid bounds (-20..125 C)")
            cleaned["temp_c"] = val
        if "humidity" in sample:
            val = float(sample["humidity"])
            if not 0.0 <= val <= 100.0:
                raise ValueError("humidity out of valid bounds (0..100%)")
            cleaned["humidity_pct"] = val
        if "power_w" in sample:
            val = float(sample["power_w"])
            if not 0.0 <= val <= 2000.0:
                raise ValueError("power_w out of valid bounds (0..2000 W)")
            cleaned["power_w"] = val
        with self._lock:
            self._external_samples[uid] = (time.monotonic(), cleaned)

    def status_summary(self) -> dict[str, Any]:
        with self._lock:
            return self._status_summary_unlocked()

    def _status_summary_unlocked(self) -> dict[str, Any]:
        return {
            "active_faults": dict(self._fault_overrides),
            "dropped_units": sorted(self._dropped_units),
        }

    def fuse(
        self, cv_results: dict[str, dict[str, Any]] | None
    ) -> tuple[list[dict[str, Any]], str | None, int, list[dict[str, float]]]:
        """Fuse CV metrics + simulated/external sensors + active overrides."""
        elapsed = time.monotonic() - self._t0
        now_mono = time.monotonic()

        with self._lock:
            overrides = dict(self._fault_overrides)
            dropped = set(self._dropped_units)
            external = dict(self._external_samples)

        units_out: list[dict[str, Any]] = []
        fft_by_unit: dict[str, list[dict[str, float]]] = {}

        for idx, uid in enumerate(UNIT_IDS):
            slot = idx + 1
            cv_u = cv_results.get(uid) if cv_results else None

            led_color = str(cv_u["led_color"]) if cv_u else "GREEN"
            blink_hz = float(cv_u["blink_hz"]) if cv_u else 0.0
            vib_peak_hz = float(cv_u["vib_peak_hz"]) if cv_u else round(0.9 + 0.1 * idx, 2)
            vib_energy = float(cv_u["vib_energy"]) if cv_u else 0.12
            dark_dur = float(cv_u.get("dark_duration_s", 0.0)) if cv_u else 0.0
            fft_bins = list(cv_u.get("fft_bins", [])) if cv_u else []

            # Baseline thermal/power inertia
            base_temp = 33.5 + idx * 0.7 + 1.4 * math.sin(elapsed * 0.25 + idx)
            base_power = 175.0 + idx * 8.0 + 9.0 * math.cos(elapsed * 0.18 + idx)
            base_hum = 44.0 + (idx % 3) * 2.0 + 0.6 * math.sin(elapsed * 0.09 + idx)

            if cv_u:
                if cv_u["status"] == "WARNING":
                    base_temp += 16.0
                    base_power += 45.0
                elif cv_u["status"] == "FAULT":
                    base_temp += 32.0
                    base_power += 110.0

            override = overrides.get(uid)
            if override == "red_blink":
                led_color = "RED"
                blink_hz = 3.8
                vib_peak_hz = max(vib_peak_hz, 6.6)
                vib_energy = max(vib_energy, 0.78)
                base_temp = max(base_temp, 68.4)
                base_power = max(base_power, 312.5)
                dark_dur = 0.0
                fft_bins = _synthetic_spectrum(vib_peak_hz)
            elif override == "high_vib":
                led_color = "RED"
                vib_peak_hz = 9.4
                vib_energy = 0.91
                base_temp = max(base_temp, 59.2)
                base_power = max(base_power, 275.0)
                dark_dur = 0.0
                fft_bins = _synthetic_spectrum(vib_peak_hz)
            elif override == "overheat":
                led_color = "RED"
                base_temp = 74.6
                base_power = 342.0
                dark_dur = 0.0
            elif override == "blackout":
                led_color = "DARK"
                blink_hz = 0.0
                dark_dur = 2.5
                base_power = max(base_power, 210.0)
            elif override == "warning":
                led_color = "AMBER"
                blink_hz = 1.3
                vib_peak_hz = max(vib_peak_hz, 4.2)
                vib_energy = max(vib_energy, 0.51)
                base_temp = max(base_temp, 54.0)
                dark_dur = 0.0
                fft_bins = _synthetic_spectrum(vib_peak_hz)

            # Use external ESP32 sample if received within the last 5 s
            if uid in external and (now_mono - external[uid][0]) < 5.0:
                ext = external[uid][1]
                base_temp = ext.get("temp_c", base_temp)
                base_power = ext.get("power_w", base_power)
                base_hum = ext.get("humidity_pct", base_hum)

            # Smooth thermal drift
            temp_c = round(0.7 * self._temps[uid] + 0.3 * base_temp, 1)
            power_w = round(0.7 * self._powers[uid] + 0.3 * base_power, 1)
            hum_pct = round(0.8 * self._humidity[uid] + 0.2 * base_hum, 1)
            if override == "overheat":
                temp_c = max(temp_c, 69.0)
            elif override == "red_blink":
                temp_c = max(temp_c, 65.5)

            with self._lock:
                self._temps[uid] = temp_c
                self._powers[uid] = power_w
                self._humidity[uid] = hum_pct

            status, reason = classify_unit(
                led_color=led_color,
                blink_hz=blink_hz,
                vib_peak_hz=vib_peak_hz,
                vib_energy=vib_energy,
                temp_c=temp_c,
                dark_duration_s=dark_dur,
                power_w=power_w,
            )
            if override:
                reason = f"[Injected: {override}] {reason}"

            fft_by_unit[uid] = fft_bins

            if uid in dropped:
                continue

            units_out.append(
                {
                    "unit_id": uid,
                    "slot": slot,
                    "status": status,
                    "led_color": led_color,
                    "blink_hz": round(blink_hz, 2),
                    "vib_peak_hz": round(vib_peak_hz, 2),
                    "vib_energy": round(vib_energy, 3),
                    "temp_c": temp_c,
                    "power_w": power_w,
                    "humidity_pct": hum_pct,
                    "stale": False,
                    "anomaly_reason": reason,
                }
            )

        # Pick highest-priority active alert unit (FAULT > WARNING)
        faults = [u for u in units_out if u["status"] == "FAULT"]
        warnings = [u for u in units_out if u["status"] == "WARNING"]
        if faults:
            target = max(faults, key=lambda u: (u["vib_energy"], u["temp_c"]))
            active_alert_unit = target["unit_id"]
            rail_target_slot = int(target["slot"])
        elif warnings:
            target = max(warnings, key=lambda u: (u["vib_energy"], u["temp_c"]))
            active_alert_unit = target["unit_id"]
            rail_target_slot = int(target["slot"])
        else:
            active_alert_unit = None
            rail_target_slot = int(units_out[0]["slot"]) if units_out else 1

        spectrum_unit = active_alert_unit or (units_out[0]["unit_id"] if units_out else "U01")
        active_fft_bins = fft_by_unit.get(spectrum_unit, [])
        return (units_out, active_alert_unit, rail_target_slot, active_fft_bins)


def _synthetic_spectrum(peak_hz: float, bins: int = 48) -> list[dict[str, float]]:
    """Generate clean Hann-shaped spectrum bins when a fault override is active."""
    out: list[dict[str, float]] = []
    for i in range(bins):
        hz = (i + 1) * (15.0 / bins)
        mag = math.exp(-((hz - peak_hz) ** 2) / (2.0 * 0.42 ** 2))
        out.append({"hz": round(hz, 2), "mag": round(min(1.0, mag), 4)})
    return out
