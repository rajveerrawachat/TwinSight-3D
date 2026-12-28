"""Deterministic synthetic video dataset generator for TwinSight-3D.

Produces:
- 50 labeled 5.0 s (150 frame) 640x480 @ 30 fps MP4 clips in `backend/data/clips/`
  (20 NORMAL, 15 WARNING, 15 FAULT) with lighting drift, noise, camera shake,
  and brief partial occlusions.
- `backend/data/labels.csv` ground-truth manifest.
- `backend/data/demo_rack.mp4`: 24 s looping live-demo clip cycling through
  nominal, warning, red-blink fault, and high-vibration fault phases.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.vision_pipeline import (
    DEFAULT_FPS,
    DEFAULT_UNIT_ROIS,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    RACK_LEFT_X,
    RACK_RIGHT_X,
    RACK_TOP_Y,
    BAY_HEIGHT,
    SLOT_COUNT,
)

# OpenCV uses BGR color order.
COLOR_BGR: dict[str, tuple[int, int, int]] = {
    "GREEN": (60, 225, 55),
    "AMBER": (20, 175, 250),
    "RED": (35, 35, 245),
    "OFF": (18, 20, 24),
}


def render_rack_frame(
    unit_configs: dict[str, dict[str, Any]],
    t_s: float,
    brightness_drift: float = 0.0,
    shake_xy: tuple[float, float] = (0.0, 0.0),
    noise_std: float = 2.0,
    occluded_units: set[str] | None = None,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Render one synthetic 640x480 BGR frame of the 8-unit rack."""
    frame = np.full((FRAME_HEIGHT, FRAME_WIDTH, 3), (18, 22, 28), dtype=np.uint8)
    sx, sy = shake_xy

    # Outer steel rack frame
    rx0 = int(round(RACK_LEFT_X + sx))
    rx1 = int(round(RACK_RIGHT_X + sx))
    ry0 = int(round(RACK_TOP_Y - 8 + sy))
    ry1 = int(round(RACK_TOP_Y + SLOT_COUNT * BAY_HEIGHT + 8 + sy))
    cv2.rectangle(frame, (rx0, ry0), (rx1, ry1), (48, 56, 68), 3)

    for roi in DEFAULT_UNIT_ROIS:
        cfg = unit_configs[roi.unit_id]
        y0 = int(round(roi.bay_y0 + sy))
        y1 = int(round(roi.bay_y0 + BAY_HEIGHT - 4 + sy))
        cv2.rectangle(frame, (rx0 + 6, y0 + 2), (rx1 - 6, y1), (26, 32, 42), -1)
        cv2.rectangle(frame, (rx0 + 6, y0 + 2), (rx1 - 6, y1), (62, 72, 86), 1)

        # Static white reference bezel fiducial (for camera shake rejection)
        ref_pt = (int(round(roi.ref_center[0] + sx)), int(round(roi.ref_center[1] + sy)))
        cv2.circle(frame, ref_pt, 4, (235, 238, 244), -1, lineType=cv2.LINE_AA)

        # Bay label text (far right, outside ROIs)
        cv2.putText(
            frame,
            roi.unit_id,
            (int(round(468 + sx)), int(round(roi.bay_cy + 5 + sy))),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (150, 165, 185),
            1,
            cv2.LINE_AA,
        )

        # LED color & blink square wave
        led_name: str = cfg.get("led_color", "GREEN")
        blink_hz: float = float(cfg.get("blink_hz", 0.0))
        blackout_after: float | None = cfg.get("blackout_after_s")

        if blackout_after is not None and t_s >= blackout_after:
            led_on = False
        elif blink_hz > 0.0:
            phase = (t_s * blink_hz + float(cfg.get("blink_phase", 0.0))) % 1.0
            led_on = phase < 0.5
        else:
            led_on = True

        led_pt = (int(round(roi.led_center[0] + sx)), int(round(roi.led_center[1] + sy)))
        led_bgr = COLOR_BGR[led_name] if led_on else COLOR_BGR["OFF"]
        cv2.circle(frame, led_pt, 12, (12, 14, 18), -1, lineType=cv2.LINE_AA)
        if led_on:
            cv2.circle(frame, led_pt, 10, led_bgr, -1, lineType=cv2.LINE_AA)
            cv2.circle(frame, led_pt, 5, tuple(min(255, c + 40) for c in led_bgr), -1, lineType=cv2.LINE_AA)
        else:
            cv2.circle(frame, led_pt, 9, COLOR_BGR["OFF"], -1, lineType=cv2.LINE_AA)

        # Temporary hand/cable occlusion bar over LED ROI
        if occluded_units and roi.unit_id in occluded_units:
            ox0, oy0, ow, oh = roi.led_roi
            cv2.rectangle(
                frame,
                (int(round(ox0 + sx)), int(round(oy0 + sy))),
                (int(round(ox0 + ow + sx)), int(round(oy0 + oh + sy))),
                (22, 24, 28),
                -1,
            )

        # Vibrating marker dot inside dark track window
        vib_hz: float = float(cfg.get("vib_hz", 1.0))
        vib_amp: float = float(cfg.get("vib_amp_px", 1.0))
        vib_phase: float = float(cfg.get("vib_phase", 0.0))
        vx0, vy0, vw, vh = roi.vib_roi
        cv2.rectangle(
            frame,
            (int(round(vx0 + sx)), int(round(vy0 + sy))),
            (int(round(vx0 + vw + sx)), int(round(vy0 + vh + sy))),
            (10, 12, 16),
            -1,
        )
        disp = vib_amp * math.sin(2.0 * math.pi * vib_hz * t_s + vib_phase)
        # Use floating-point Gaussian blob for accurate sub-pixel centroid tracking.
        mx = roi.vib_center[0] + disp + sx
        my = roi.vib_center[1] + sy
        x_lo = max(0, int(math.floor(mx - 10)))
        x_hi = min(FRAME_WIDTH, int(math.ceil(mx + 11)))
        y_lo = max(0, int(math.floor(my - 10)))
        y_hi = min(FRAME_HEIGHT, int(math.ceil(my + 11)))
        if x_hi > x_lo and y_hi > y_lo:
            yy, xx = np.mgrid[y_lo:y_hi, x_lo:x_hi].astype(np.float32)
            blob = 240.0 * np.exp(-((xx - mx) ** 2 + (yy - my) ** 2) / (2.0 * 2.6 ** 2))
            patch = frame[y_lo:y_hi, x_lo:x_hi].astype(np.float32)
            patch[:, :, 0] = np.maximum(patch[:, :, 0], blob * 0.92)
            patch[:, :, 1] = np.maximum(patch[:, :, 1], blob * 0.98)
            patch[:, :, 2] = np.maximum(patch[:, :, 2], blob)
            frame[y_lo:y_hi, x_lo:x_hi] = np.clip(patch, 0, 255).astype(np.uint8)

    # Apply global brightness drift & subtle Gaussian noise
    arr = frame.astype(np.float32) + brightness_drift
    if rng is not None and noise_std > 0.0:
        arr += rng.normal(0.0, noise_std, size=arr.shape).astype(np.float32)
    return np.clip(arr, 0, 255).astype(np.uint8)


def _base_normal_configs(rng: np.random.Generator) -> dict[str, dict[str, Any]]:
    cfgs: dict[str, dict[str, Any]] = {}
    for roi in DEFAULT_UNIT_ROIS:
        heartbeat = float(rng.uniform(0.25, 0.45)) if rng.random() < 0.35 else 0.0
        cfgs[roi.unit_id] = {
            "led_color": "GREEN",
            "blink_hz": heartbeat,
            "blink_phase": float(rng.uniform(0.0, 1.0)),
            "vib_hz": float(rng.uniform(0.5, 1.5)),
            "vib_amp_px": float(rng.uniform(0.8, 1.8)),
            "vib_phase": float(rng.uniform(0.0, 2.0 * math.pi)),
            "blackout_after_s": None,
        }
    return cfgs


def _write_clip(path: Path, frames_count: int, fps: float, frame_fn) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (FRAME_WIDTH, FRAME_HEIGHT))
    if not writer.isOpened():
        raise RuntimeError(f"Failed to open VideoWriter for {path}")
    try:
        for i in range(frames_count):
            t_s = i / fps
            writer.write(frame_fn(i, t_s))
    finally:
        writer.release()


def generate_dataset(out_dir: Path | None = None, seed: int = 42) -> tuple[Path, Path]:
    """Generate 50 labeled evaluation clips, labels.csv, and demo_rack.mp4."""
    base_dir = out_dir or (Path(__file__).resolve().parent / "data")
    clips_dir = base_dir / "clips"
    labels_path = base_dir / "labels.csv"
    demo_path = base_dir / "demo_rack.mp4"
    clips_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    fps = DEFAULT_FPS
    clip_frames = int(round(5.0 * fps))  # 150 frames

    specs: list[tuple[str, str]] = (
        [("NORMAL", "normal")] * 20
        + [("WARNING", "amber_blink")] * 8
        + [("WARNING", "elevated_vib")] * 7
        + [("FAULT", "red_blink")] * 6
        + [("FAULT", "blackout")] * 4
        + [("FAULT", "severe_vib")] * 5
    )

    rows: list[dict[str, Any]] = []
    for idx, (label, mode) in enumerate(specs, start=1):
        cfgs = _base_normal_configs(rng)
        target_unit = f"U{int(rng.integers(1, SLOT_COUNT + 1)):02d}"
        target_cfg = cfgs[target_unit]
        temp_c = float(rng.uniform(30.0, 40.0))
        power_w = float(rng.uniform(160.0, 220.0))

        if mode == "amber_blink":
            target_cfg["led_color"] = "AMBER"
            target_cfg["blink_hz"] = float(rng.uniform(1.0, 1.5))
            temp_c = float(rng.uniform(50.5, 58.0))
        elif mode == "elevated_vib":
            target_cfg["vib_hz"] = float(rng.uniform(3.0, 5.0))
            target_cfg["vib_amp_px"] = float(rng.uniform(4.0, 5.8))
            temp_c = float(rng.uniform(44.0, 52.0))
        elif mode == "red_blink":
            target_cfg["led_color"] = "RED"
            target_cfg["blink_hz"] = float(rng.uniform(3.0, 5.0))
            temp_c = float(rng.uniform(62.0, 72.0))
            power_w = float(rng.uniform(250.0, 320.0))
        elif mode == "blackout":
            target_cfg["blackout_after_s"] = 0.5
            power_w = float(rng.uniform(190.0, 260.0))
            temp_c = float(rng.uniform(40.0, 48.0))
        elif mode == "severe_vib":
            target_cfg["vib_hz"] = float(rng.uniform(6.2, 12.0))
            target_cfg["vib_amp_px"] = float(rng.uniform(6.0, 8.8))
            temp_c = float(rng.uniform(54.0, 66.0))
            power_w = float(rng.uniform(240.0, 310.0))

        drift_amp = float(rng.uniform(8.0, 16.0))
        drift_hz = float(rng.uniform(0.15, 0.45))
        shake_amp = float(rng.uniform(0.8, 1.6))
        shake_hz = float(rng.uniform(0.8, 2.2))
        has_occlusion = rng.random() < 0.35
        occ_start = float(rng.uniform(1.5, 3.0))
        occ_unit = target_unit if (has_occlusion and mode != "blackout") else (
            f"U{int(rng.integers(1, SLOT_COUNT + 1)):02d}" if has_occlusion else None
        )

        clip_name = f"clip_{idx:03d}_{label.lower()}.mp4"
        clip_path = clips_dir / clip_name

        def make_frame(_i: int, t_s: float) -> np.ndarray:
            drift = drift_amp * math.sin(2.0 * math.pi * drift_hz * t_s)
            sx = shake_amp * math.sin(2.0 * math.pi * shake_hz * t_s)
            sy = 0.6 * shake_amp * math.cos(2.0 * math.pi * (shake_hz * 0.7) * t_s)
            occluded: set[str] | None = None
            if occ_unit is not None and occ_start <= t_s < occ_start + 0.4:
                occluded = {occ_unit}
            return render_rack_frame(
                cfgs,
                t_s=t_s,
                brightness_drift=drift,
                shake_xy=(sx, sy),
                noise_std=2.0,
                occluded_units=occluded,
                rng=rng,
            )

        _write_clip(clip_path, clip_frames, fps, make_frame)

        rows.append(
            {
                "clip_path": str(clip_path.relative_to(base_dir.parent.parent)),
                "unit_id": target_unit if label != "NORMAL" else "ALL",
                "label": label,
                "fault_mode": mode,
                "blink_hz": round(float(target_cfg["blink_hz"]), 3),
                "vib_hz": round(float(target_cfg["vib_hz"]), 3),
                "temp_c": round(temp_c, 2),
                "power_w": round(power_w, 2),
            }
        )

    with labels_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "clip_path",
                "unit_id",
                "label",
                "fault_mode",
                "blink_hz",
                "vib_hz",
                "temp_c",
                "power_w",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    # 24 s live looping demo video
    demo_rng = np.random.default_rng(seed + 100)
    demo_frames = int(round(24.0 * fps))

    def demo_frame(_i: int, t_s: float) -> np.ndarray:
        cfgs = _base_normal_configs(np.random.default_rng(1234))
        for uid, c in cfgs.items():
            c["blink_hz"] = 0.35 if uid in ("U01", "U05") else 0.0
            c["vib_hz"] = 1.0
            c["vib_amp_px"] = 1.1
        if 6.0 <= t_s < 12.0:
            cfgs["U03"].update(
                {"led_color": "AMBER", "blink_hz": 1.2, "vib_hz": 4.0, "vib_amp_px": 4.8}
            )
        elif 12.0 <= t_s < 18.0:
            cfgs["U03"].update(
                {"led_color": "RED", "blink_hz": 3.6, "vib_hz": 6.5, "vib_amp_px": 7.0}
            )
        elif 18.0 <= t_s < 24.0:
            cfgs["U07"].update(
                {"led_color": "RED", "blink_hz": 4.0, "vib_hz": 9.2, "vib_amp_px": 8.2}
            )
        drift = 8.0 * math.sin(2.0 * math.pi * 0.2 * t_s)
        sx = 0.8 * math.sin(2.0 * math.pi * 1.1 * t_s)
        sy = 0.5 * math.cos(2.0 * math.pi * 0.7 * t_s)
        return render_rack_frame(
            cfgs,
            t_s=t_s,
            brightness_drift=drift,
            shake_xy=(sx, sy),
            noise_std=1.6,
            rng=demo_rng,
        )

    _write_clip(demo_path, demo_frames, fps, demo_frame)
    print(f"Generated {len(rows)} clips -> {clips_dir}")
    print(f"Saved labels -> {labels_path}")
    print(f"Generated demo clip -> {demo_path}")
    return labels_path, demo_path


if __name__ == "__main__":
    generate_dataset()
