"""Unit tests for TwinSight-3D OpenCV LED, blackout, FFT, and ESP32 parsing."""

from __future__ import annotations

import math

import numpy as np

from backend.esp32_bridge import parse_serial_line
from backend.make_synth_videos import render_rack_frame
from backend.vision_pipeline import (
    DEFAULT_FPS,
    UNIT_IDS,
    RackVisionPipeline,
    baseline_unwindowed_centroid_fft,
    baseline_unwindowed_framediff_fft,
    detect_fft_peak,
)


def _nominal_configs() -> dict[str, dict]:
    return {
        uid: {
            "led_color": "GREEN",
            "blink_hz": 0.0,
            "blink_phase": 0.0,
            "vib_hz": 1.0,
            "vib_amp_px": 1.0,
            "vib_phase": 0.0,
            "blackout_after_s": None,
        }
        for uid in UNIT_IDS
    }


def _run_synthetic(
    cfgs: dict[str, dict],
    duration_s: float = 5.0,
    fps: float = DEFAULT_FPS,
    shake_amp: float = 0.0,
    occlude_fn=None,
    powers_w: dict[str, float] | None = None,
    temps_c: dict[str, float] | None = None,
) -> dict[str, dict]:
    pipe = RackVisionPipeline(fps=fps)
    n_frames = int(round(duration_s * fps))
    last: dict[str, dict] = {}
    for i in range(n_frames):
        t_s = i / fps
        sx = shake_amp * math.sin(2.0 * math.pi * 1.4 * t_s)
        sy = 0.6 * shake_amp * math.cos(2.0 * math.pi * 0.9 * t_s)
        occ = occlude_fn(t_s) if occlude_fn else None
        frame = render_rack_frame(
            cfgs,
            t_s=t_s,
            brightness_drift=6.0 * math.sin(2.0 * math.pi * 0.25 * t_s),
            shake_xy=(sx, sy),
            noise_std=1.2,
            occluded_units=occ,
            rng=np.random.default_rng(100 + i),
        )
        last = pipe.process_frame(frame, timestamp_s=t_s, temps_c=temps_c, powers_w=powers_w)
    return last


def test_constant_on_green_is_normal() -> None:
    res = _run_synthetic(_nominal_configs(), duration_s=5.0)
    u1 = res["U01"]
    assert u1["led_color"] == "GREEN"
    assert u1["blink_hz"] == 0.0
    assert u1["status"] == "NORMAL"


def test_red_blink_4hz_detected_as_fault() -> None:
    cfgs = _nominal_configs()
    cfgs["U03"].update({"led_color": "RED", "blink_hz": 4.0})
    res = _run_synthetic(cfgs, duration_s=5.0)
    u3 = res["U03"]
    assert u3["led_color"] == "RED"
    assert abs(u3["blink_hz"] - 4.0) <= 0.4
    assert u3["status"] == "FAULT"


def test_amber_blink_1p2hz_detected_as_warning() -> None:
    cfgs = _nominal_configs()
    cfgs["U05"].update({"led_color": "AMBER", "blink_hz": 1.2})
    res = _run_synthetic(cfgs, duration_s=5.0)
    u5 = res["U05"]
    assert u5["led_color"] == "AMBER"
    assert abs(u5["blink_hz"] - 1.2) <= 0.3
    assert u5["status"] == "WARNING"


def test_sustained_blackout_triggers_fault() -> None:
    cfgs = _nominal_configs()
    cfgs["U04"]["blackout_after_s"] = 0.5
    powers = {uid: 210.0 for uid in UNIT_IDS}
    res = _run_synthetic(cfgs, duration_s=3.5, powers_w=powers)
    assert res["U04"]["led_color"] == "DARK"
    assert res["U04"]["status"] == "FAULT"


def test_transient_occlusion_does_not_false_alarm() -> None:
    cfgs = _nominal_configs()
    res = _run_synthetic(
        cfgs,
        duration_s=4.0,
        occlude_fn=lambda t: {"U02"} if 2.0 <= t < 2.4 else None,
        powers_w={uid: 200.0 for uid in UNIT_IDS},
    )
    assert res["U02"]["status"] == "NORMAL"


def test_hann_fft_6hz_accuracy_and_beats_baselines() -> None:
    target_freqs = [2.7, 4.3, 6.0, 9.5]
    errs_hann: list[float] = []
    errs_unwin_c: list[float] = []
    errs_unwin_d: list[float] = []

    for f_true in target_freqs:
        cfgs = _nominal_configs()
        cfgs["U06"].update({"vib_hz": f_true, "vib_amp_px": 7.0})
        res = _run_synthetic(cfgs, duration_s=5.0, shake_amp=1.2)
        u6 = res["U06"]
        f_hann, _, _ = detect_fft_peak(u6["_proj_signal"], fps=DEFAULT_FPS)
        f_uc = baseline_unwindowed_centroid_fft(u6["_proj_signal"], fps=DEFAULT_FPS)
        f_ud = baseline_unwindowed_framediff_fft(u6["_frame_diff"], fps=DEFAULT_FPS)
        errs_hann.append(abs(f_hann - f_true))
        errs_unwin_c.append(abs(f_uc - f_true))
        errs_unwin_d.append(abs(f_ud - f_true))
        if f_true == 6.0:
            assert abs(f_hann - 6.0) <= 0.3

    assert float(np.mean(errs_hann)) < float(np.mean(errs_unwin_c))
    assert float(np.mean(errs_hann)) < float(np.mean(errs_unwin_d))


def test_common_mode_camera_shake_rejected() -> None:
    cfgs = _nominal_configs()
    cfgs["U07"].update({"vib_hz": 0.0, "vib_amp_px": 0.0})
    res = _run_synthetic(cfgs, duration_s=5.0, shake_amp=2.0)
    assert res["U07"]["vib_energy"] < 0.25
    assert res["U07"]["status"] == "NORMAL"


def test_esp32_serial_parser_validation() -> None:
    ok = parse_serial_line('{"unit_id": "U01", "temp_c": 29.4, "humidity": 52}')
    assert ok == {"unit_id": "U01", "temp_c": 29.4, "humidity": 52.0}
    assert parse_serial_line("not json") is None
    assert parse_serial_line('{"unit_id": "U99", "temp_c": 30.0}') is None
    assert parse_serial_line('{"unit_id": "U01", "temp_c": 500.0}') is None
    assert parse_serial_line('{"unit_id": "U01"}') is None
