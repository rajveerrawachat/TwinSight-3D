"""Core OpenCV + Hann-windowed FFT vision pipeline for TwinSight-3D.

Shared ROI coordinates (`DEFAULT_UNIT_ROIS`) are exported so both the synthetic
video generator (`make_synth_videos.py`) and live detector stay aligned.

Signal-processing note (Nyquist-Shannon limit):
At `fps = 30.0`, alias-free observable frequency is strictly `f_Nyquist = 15.0 Hz`.
See `.agent-context/DECISIONS.md` ADR-003 for why vibration tracking uses
reference-stabilized signed-centroid displacement rather than |frame_t - frame_{t-1}|.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

FRAME_WIDTH = 640
FRAME_HEIGHT = 480
DEFAULT_FPS = 30.0
NYQUIST_HZ = DEFAULT_FPS / 2.0

UNIT_IDS: tuple[str, ...] = ("U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08")
SLOT_COUNT = len(UNIT_IDS)

RACK_LEFT_X = 120
RACK_RIGHT_X = 520
RACK_TOP_Y = 24
BAY_HEIGHT = 54

BLINK_WINDOW_FRAMES = 90  # 3.0 s at 30 fps
FFT_WINDOW_FRAMES = 128   # 4.27 s at 30 fps (delta_f ~= 0.234 Hz)
COLOR_WINDOW_FRAMES = 75  # 2.5 s lit-frame memory (covers 0.25 Hz heartbeat OFF phase)
BLACKOUT_MIN_SECONDS = 2.5  # Exceeds max slow-heartbeat OFF half-cycle (2.0 s at 0.25 Hz)
POWER_ON_THRESHOLD_W = 50.0
VIB_RMS_FULL_SCALE_PX = 6.5
FFT_EXPORT_BINS = 48


@dataclass(frozen=True)
class UnitROI:
    """Pixel-space ROIs (x, y, w, h) for a single rack unit bay."""

    unit_id: str
    slot: int
    bay_y0: int
    bay_cy: int
    ref_roi: tuple[int, int, int, int]
    led_roi: tuple[int, int, int, int]
    vib_roi: tuple[int, int, int, int]
    ref_center: tuple[int, int]
    led_center: tuple[int, int]
    vib_center: tuple[int, int]


def build_default_unit_rois() -> list[UnitROI]:
    """Build 8 non-overlapping stacked bays ordered U08 (top) to U01 (bottom)."""
    rois: list[UnitROI] = []
    for slot in range(1, SLOT_COUNT + 1):
        unit_id = f"U{slot:02d}"
        row = SLOT_COUNT - slot
        y0 = RACK_TOP_Y + row * BAY_HEIGHT
        cy = y0 + BAY_HEIGHT // 2
        ref_cx, led_cx, vib_cx = 160, 235, 380
        rois.append(
            UnitROI(
                unit_id=unit_id,
                slot=slot,
                bay_y0=y0,
                bay_cy=cy,
                ref_roi=(ref_cx - 14, cy - 14, 28, 28),
                led_roi=(led_cx - 17, cy - 17, 34, 34),
                vib_roi=(vib_cx - 38, cy - 20, 76, 40),
                ref_center=(ref_cx, cy),
                led_center=(led_cx, cy),
                vib_center=(vib_cx, cy),
            )
        )
    return rois


DEFAULT_UNIT_ROIS: list[UnitROI] = build_default_unit_rois()
UNIT_ROI_MAP: dict[str, UnitROI] = {roi.unit_id: roi for roi in DEFAULT_UNIT_ROIS}


def _crop(frame: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = roi
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(frame.shape[1], x + w)
    y1 = min(frame.shape[0], y + h)
    return frame[y0:y1, x0:x1]


def extract_bright_centroid(gray_roi: np.ndarray) -> tuple[float, float] | None:
    """Compute background-subtracted intensity-weighted centroid inside a grayscale ROI."""
    if gray_roi.size == 0:
        return None
    roi_f = gray_roi.astype(np.float32)
    p50 = float(np.percentile(roi_f, 50))
    p99 = float(np.percentile(roi_f, 99))
    if p99 - p50 < 25.0:
        return None
    thresh = max(60.0, p50 + 0.35 * (p99 - p50))
    weights = np.clip(roi_f - thresh, 0.0, None)
    total = float(np.sum(weights))
    if total < 1e-3:
        return None
    ys, xs = np.indices(weights.shape, dtype=np.float32)
    cx = float(np.sum(xs * weights) / total)
    cy = float(np.sum(ys * weights) / total)
    return (cx, cy)


def classify_led_hsv_frame(bgr_roi: np.ndarray, min_lit_pixels: int = 12) -> str | None:
    """Classify a single LED ROI frame into RED, AMBER, GREEN, or None if dark."""
    if bgr_roi.size == 0:
        return None
    hsv = cv2.cvtColor(bgr_roi, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0]
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    lit = (sat >= 80) & (val >= 80)
    lit_count = int(np.count_nonzero(lit))
    if lit_count < min_lit_pixels:
        return None
    lit_h = hue[lit]
    red_count = int(np.count_nonzero((lit_h <= 12) | (lit_h >= 165)))
    amber_count = int(np.count_nonzero((lit_h >= 13) & (lit_h <= 35)))
    green_count = int(np.count_nonzero((lit_h >= 36) & (lit_h <= 90)))
    counts = {"RED": red_count, "AMBER": amber_count, "GREEN": green_count}
    best_color = max(counts, key=counts.get)
    if counts[best_color] == 0:
        return None
    return best_color


def detect_blink_hz(
    brightness_buf: deque[float] | list[float],
    timestamps_buf: deque[float] | list[float] | None = None,
    fps: float = DEFAULT_FPS,
) -> float:
    """Estimate LED blink rate (Hz) using adaptive Schmitt hysteresis and rising edges."""
    n = len(brightness_buf)
    if n < 6:
        return 0.0
    vals = np.asarray(brightness_buf, dtype=np.float64)
    v_min = float(np.min(vals))
    v_max = float(np.max(vals))
    contrast = v_max - v_min
    if contrast < 45.0 or (contrast / max(v_max, 1.0)) < 0.30:
        return 0.0

    tau = 0.5 * (v_max + v_min)
    hyst = 0.15 * contrast
    low_thr = tau - hyst
    high_thr = tau + hyst

    if timestamps_buf is not None and len(timestamps_buf) == n:
        ts = np.asarray(timestamps_buf, dtype=np.float64)
    else:
        ts = np.arange(n, dtype=np.float64) / fps

    state = bool(vals[0] >= tau)
    edge_times: list[float] = []
    for idx in range(1, n):
        v = float(vals[idx])
        if not state and v >= high_thr:
            state = True
            edge_times.append(float(ts[idx]))
        elif state and v <= low_thr:
            state = False

    if len(edge_times) == 0:
        return 0.0
    if len(edge_times) >= 2:
        span = edge_times[-1] - edge_times[0]
        if span > 1e-6:
            return round(float((len(edge_times) - 1) / span), 3)
    window_sec = max(float(ts[-1] - ts[0]), n / fps)
    return round(float(len(edge_times) / window_sec), 3)


def _project_principal_axis(dx_buf: np.ndarray, dy_buf: np.ndarray) -> np.ndarray:
    """Project centered 2D displacement (dx, dy) onto its dominant oscillation axis."""
    pts = np.column_stack((dx_buf - np.mean(dx_buf), dy_buf - np.mean(dy_buf)))
    if pts.shape[0] < 4:
        return pts[:, 0]
    cov = np.dot(pts.T, pts) / max(pts.shape[0] - 1, 1)
    eigvals, eigvecs = np.linalg.eigh(cov)
    principal = eigvecs[:, int(np.argmax(eigvals))]
    return pts @ principal


def _downsample_spectrum(
    freqs: np.ndarray, mag: np.ndarray, num_bins: int = FFT_EXPORT_BINS
) -> list[dict[str, float]]:
    """Convert non-DC FFT spectrum (0..Nyquist) into compact normalized frontend bins."""
    if freqs.size <= 1 or mag.size <= 1:
        return []
    f_pos = freqs[1:]
    m_pos = mag[1:]
    m_max = float(np.max(m_pos))
    m_norm = m_pos / m_max if m_max > 1e-9 else np.zeros_like(m_pos)
    if len(f_pos) <= num_bins:
        return [
            {"hz": round(float(f), 2), "mag": round(float(m), 4)}
            for f, m in zip(f_pos, m_norm)
        ]
    edges = np.linspace(0, len(f_pos), num_bins + 1, dtype=int)
    out: list[dict[str, float]] = []
    for i in range(num_bins):
        s_idx, e_idx = int(edges[i]), int(edges[i + 1])
        if e_idx <= s_idx:
            continue
        out.append(
            {
                "hz": round(float(np.mean(f_pos[s_idx:e_idx])), 2),
                "mag": round(float(np.max(m_norm[s_idx:e_idx])), 4),
            }
        )
    return out


def detect_fft_peak(
    signal_buf: deque[float] | list[float] | np.ndarray,
    fps: float = DEFAULT_FPS,
    include_bins: bool = True,
) -> tuple[float, float, list[dict[str, float]]]:
    """Compute DC-removed Hann-windowed rFFT peak (log-parabolic sub-bin interpolation)."""
    s = np.asarray(signal_buf, dtype=np.float64)
    n = s.size
    if n < 16:
        return (0.0, 0.0, [])
    s_centered = s - np.mean(s)
    rms_px = float(np.sqrt(np.mean(s_centered ** 2)))
    vib_energy = float(np.clip(rms_px / VIB_RMS_FULL_SCALE_PX, 0.0, 1.0))

    window = np.hanning(n)
    mag = np.abs(np.fft.rfft(s_centered * window))
    freqs = np.fft.rfftfreq(n, d=1.0 / fps)
    if mag.size <= 2:
        return (0.0, round(vib_energy, 4), [])

    k = int(np.argmax(mag[1:]) + 1)
    if 1 <= k < mag.size - 1:
        a = float(np.log(mag[k - 1] + 1e-12))
        b = float(np.log(mag[k] + 1e-12))
        c = float(np.log(mag[k + 1] + 1e-12))
        denom = a - 2.0 * b + c
        delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
        delta = float(np.clip(delta, -0.5, 0.5))
        peak_hz = float((k + delta) * (fps / n))
    else:
        peak_hz = float(freqs[k])

    peak_hz = float(np.clip(peak_hz, 0.0, fps / 2.0))
    bins = _downsample_spectrum(freqs, mag) if include_bins else []
    return (round(peak_hz, 3), round(vib_energy, 4), bins)


def baseline_unwindowed_centroid_fft(
    signal_buf: deque[float] | list[float] | np.ndarray,
    fps: float = DEFAULT_FPS,
) -> float:
    """Ablation baseline: unwindowed rFFT bin-argmax on signed centroid displacement."""
    s = np.asarray(signal_buf, dtype=np.float64)
    if s.size < 16:
        return 0.0
    mag = np.abs(np.fft.rfft(s))
    freqs = np.fft.rfftfreq(s.size, d=1.0 / fps)
    if mag.size <= 2:
        return 0.0
    k = int(np.argmax(mag[1:]) + 1)
    return round(float(freqs[k]), 3)


def baseline_unwindowed_framediff_fft(
    diff_buf: deque[float] | list[float] | np.ndarray,
    fps: float = DEFAULT_FPS,
) -> float:
    """Ablation baseline: unwindowed rFFT on mean absolute frame-difference magnitude.

    Demonstrates spectral leakage and 2f rectification bias on sinusoidal motion.
    """
    s = np.asarray(diff_buf, dtype=np.float64)
    if s.size < 16:
        return 0.0
    mag = np.abs(np.fft.rfft(s))
    freqs = np.fft.rfftfreq(s.size, d=1.0 / fps)
    if mag.size <= 2:
        return 0.0
    k = int(np.argmax(mag[1:]) + 1)
    return round(float(freqs[k]), 3)


def baseline_rgb_classify(bgr_led_roi: np.ndarray) -> str:
    """Naive fixed RGB channel-threshold baseline (no HSV, contrast, blink, or FFT)."""
    if bgr_led_roi.size == 0:
        return "NORMAL"
    mean_bgr = np.mean(bgr_led_roi.reshape(-1, 3), axis=0)
    b, g, r = float(mean_bgr[0]), float(mean_bgr[1]), float(mean_bgr[2])
    if r > 90.0 and r > g * 1.45 and r > b * 1.45:
        return "FAULT"
    if r > 80.0 and g > 65.0 and b < 75.0:
        return "WARNING"
    return "NORMAL"


def classify_unit(
    led_color: str,
    blink_hz: float,
    vib_peak_hz: float,
    vib_energy: float,
    temp_c: float,
    dark_duration_s: float = 0.0,
    power_w: float = 180.0,
) -> tuple[str, str]:
    """Deterministic, explainable health classification for one rack unit."""
    reasons_fault: list[str] = []
    reasons_warn: list[str] = []

    if led_color == "RED":
        reasons_fault.append("Red LED active")
    if blink_hz > 2.0:
        reasons_fault.append(f"Rapid blink ({blink_hz:.1f} Hz > 2.0 Hz)")
    if dark_duration_s >= BLACKOUT_MIN_SECONDS and power_w > POWER_ON_THRESHOLD_W:
        reasons_fault.append(
            f"Sustained blackout ({dark_duration_s:.1f} s dark while {power_w:.0f} W ON)"
        )
    if vib_peak_hz >= 6.0 and vib_energy >= 0.35:
        reasons_fault.append(f"High vibration peak ({vib_peak_hz:.2f} Hz)")
    if temp_c >= 65.0:
        reasons_fault.append(f"Overheat ({temp_c:.1f} C >= 65 C)")

    if reasons_fault:
        return ("FAULT", " + ".join(reasons_fault))

    if led_color == "AMBER":
        reasons_warn.append("Amber LED active")
    if 0.5 < blink_hz <= 2.0:
        reasons_warn.append(f"Elevated blink ({blink_hz:.1f} Hz)")
    if 3.0 <= vib_peak_hz < 6.0 and vib_energy >= 0.25:
        reasons_warn.append(f"Elevated vibration ({vib_peak_hz:.2f} Hz)")
    if 50.0 <= temp_c < 65.0:
        reasons_warn.append(f"Elevated temp ({temp_c:.1f} C)")

    if reasons_warn:
        return ("WARNING", " + ".join(reasons_warn))

    return ("NORMAL", "All indicators nominal")


@dataclass
class _UnitState:
    brightness: deque[float]
    timestamps: deque[float]
    colors: deque[str | None]
    dx: deque[float]
    dy: deque[float]
    frame_diff: deque[float]
    prev_vib_gray: np.ndarray | None = None
    last_ref_centroid: tuple[float, float] = (14.0, 14.0)
    last_vib_centroid: tuple[float, float] = (38.0, 20.0)
    dark_since_ts: float | None = None


class RackVisionPipeline:
    """Real-time OpenCV LED + vibration analyzer supporting MP4 files and webcams."""

    def __init__(
        self,
        rois: list[UnitROI] | None = None,
        fps: float = DEFAULT_FPS,
        video_path: str | Path | None = None,
        source: str = "video_file",
    ) -> None:
        self.rois = list(rois) if rois is not None else list(DEFAULT_UNIT_ROIS)
        self.fps = float(fps)
        self.video_path = Path(video_path) if video_path is not None else None
        self.source = source
        self._cap: cv2.VideoCapture | None = None
        self._frame_idx = 0
        self._states: dict[str, _UnitState] = {
            roi.unit_id: _UnitState(
                brightness=deque(maxlen=BLINK_WINDOW_FRAMES),
                timestamps=deque(maxlen=BLINK_WINDOW_FRAMES),
                colors=deque(maxlen=COLOR_WINDOW_FRAMES),
                dx=deque(maxlen=FFT_WINDOW_FRAMES),
                dy=deque(maxlen=FFT_WINDOW_FRAMES),
                frame_diff=deque(maxlen=FFT_WINDOW_FRAMES),
                last_ref_centroid=(roi.ref_roi[2] / 2.0, roi.ref_roi[3] / 2.0),
                last_vib_centroid=(roi.vib_roi[2] / 2.0, roi.vib_roi[3] / 2.0),
            )
            for roi in self.rois
        }

    def reset_buffers(self) -> None:
        """Clear rolling temporal buffers (used when switching source or clip)."""
        self._frame_idx = 0
        for roi in self.rois:
            st = self._states[roi.unit_id]
            st.brightness.clear()
            st.timestamps.clear()
            st.colors.clear()
            st.dx.clear()
            st.dy.clear()
            st.frame_diff.clear()
            st.prev_vib_gray = None
            st.last_ref_centroid = (roi.ref_roi[2] / 2.0, roi.ref_roi[3] / 2.0)
            st.last_vib_centroid = (roi.vib_roi[2] / 2.0, roi.vib_roi[3] / 2.0)
            st.dark_since_ts = None

    def open_source(self, source: str | None = None) -> tuple[str, str | None]:
        """Open video_file or webcam; returns (active_source, fallback_message)."""
        target = source or self.source
        self.release()
        self.reset_buffers()

        if target == "webcam":
            cap = cv2.VideoCapture(0)
            if cap.isOpened():
                self._cap = cap
                self.source = "webcam"
                measured_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                if 5.0 <= measured_fps <= 120.0:
                    self.fps = measured_fps
                return ("webcam", None)
            cap.release()
            msg = "Webcam 0 unavailable; falling back to demo_rack.mp4"
            logger.warning(msg)
            self._open_video_file()
            return (self.source, msg)

        self._open_video_file()
        return (self.source, None)

    def _open_video_file(self) -> None:
        if self.video_path is not None and self.video_path.exists():
            cap = cv2.VideoCapture(str(self.video_path))
            if cap.isOpened():
                self._cap = cap
                self.source = "video_file"
                file_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                if 5.0 <= file_fps <= 120.0:
                    self.fps = file_fps
                return
            cap.release()
            logger.warning("Failed to open video file %s", self.video_path)
        self._cap = None
        self.source = "sim_fallback"

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def read_frame(self) -> np.ndarray | None:
        """Read next frame, looping seamlessly for video_file sources."""
        if self._cap is None:
            return None
        ok, frame = self._cap.read()
        if not ok and self.source == "video_file":
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        if frame.shape[1] != FRAME_WIDTH or frame.shape[0] != FRAME_HEIGHT:
            frame = cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT))
        return frame

    def process_frame(
        self,
        frame: np.ndarray,
        timestamp_s: float | None = None,
        temps_c: dict[str, float] | None = None,
        powers_w: dict[str, float] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Process a single BGR frame and return per-unit CV metrics and classifications."""
        if timestamp_s is None:
            timestamp_s = self._frame_idx / self.fps
        self._frame_idx += 1

        results: dict[str, dict[str, Any]] = {}
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        for roi in self.rois:
            st = self._states[roi.unit_id]
            led_bgr = _crop(frame, roi.led_roi)
            led_hsv = cv2.cvtColor(led_bgr, cv2.COLOR_BGR2HSV)
            v_p95 = float(np.percentile(led_hsv[:, :, 2], 95)) if led_hsv.size else 0.0
            color_now = classify_led_hsv_frame(led_bgr)

            st.brightness.append(v_p95)
            st.timestamps.append(timestamp_s)
            st.colors.append(color_now)

            if color_now is None and v_p95 < 55.0:
                if st.dark_since_ts is None:
                    st.dark_since_ts = timestamp_s
                dark_duration_s = max(0.0, timestamp_s - st.dark_since_ts)
            else:
                st.dark_since_ts = None
                dark_duration_s = 0.0

            # Prefer lit frames from the most recent ~1.0 s so color transitions (e.g. GREEN -> blinking RED)
            # react rapidly, falling back to the 2.5 s memory buffer during slow-heartbeat OFF half-cycles.
            recent_lit = [c for c in list(st.colors)[-30:] if c is not None]
            lit_colors = recent_lit if recent_lit else [c for c in st.colors if c is not None]
            if dark_duration_s >= BLACKOUT_MIN_SECONDS or not lit_colors:
                led_color = "DARK"
            else:
                led_color = max(set(lit_colors), key=lit_colors.count)

            blink_hz = detect_blink_hz(st.brightness, st.timestamps, fps=self.fps)

            ref_gray = _crop(gray, roi.ref_roi)
            vib_gray = _crop(gray, roi.vib_roi)
            ref_c = extract_bright_centroid(ref_gray)
            if ref_c is not None:
                st.last_ref_centroid = ref_c
            vib_c = extract_bright_centroid(vib_gray)
            if vib_c is not None:
                st.last_vib_centroid = vib_c

            dx = (roi.vib_roi[0] + st.last_vib_centroid[0]) - (
                roi.ref_roi[0] + st.last_ref_centroid[0]
            )
            dy = (roi.vib_roi[1] + st.last_vib_centroid[1]) - (
                roi.ref_roi[1] + st.last_ref_centroid[1]
            )
            st.dx.append(dx)
            st.dy.append(dy)

            if st.prev_vib_gray is not None and st.prev_vib_gray.shape == vib_gray.shape:
                diff_mag = float(
                    np.mean(np.abs(vib_gray.astype(np.float32) - st.prev_vib_gray.astype(np.float32)))
                )
            else:
                diff_mag = 0.0
            st.prev_vib_gray = vib_gray.copy()
            st.frame_diff.append(diff_mag)

            if len(st.dx) >= 16:
                proj = _project_principal_axis(
                    np.asarray(st.dx, dtype=np.float64),
                    np.asarray(st.dy, dtype=np.float64),
                )
                vib_peak_hz, vib_energy, fft_bins = detect_fft_peak(proj, fps=self.fps)
            else:
                proj = np.asarray([], dtype=np.float64)
                vib_peak_hz, vib_energy, fft_bins = (0.0, 0.0, [])

            temp_c = float(temps_c.get(roi.unit_id, 34.0)) if temps_c else 34.0
            power_w = float(powers_w.get(roi.unit_id, 180.0)) if powers_w else 180.0
            status, reason = classify_unit(
                led_color=led_color,
                blink_hz=blink_hz,
                vib_peak_hz=vib_peak_hz,
                vib_energy=vib_energy,
                temp_c=temp_c,
                dark_duration_s=dark_duration_s,
                power_w=power_w,
            )

            results[roi.unit_id] = {
                "unit_id": roi.unit_id,
                "slot": roi.slot,
                "status": status,
                "led_color": led_color,
                "blink_hz": blink_hz,
                "vib_peak_hz": vib_peak_hz,
                "vib_energy": vib_energy,
                "dark_duration_s": round(dark_duration_s, 3),
                "anomaly_reason": reason,
                "fft_bins": fft_bins,
                "_proj_signal": proj,
                "_frame_diff": np.asarray(st.frame_diff, dtype=np.float64),
                "_led_bgr": led_bgr,
            }
        return results

    def step(
        self,
        temps_c: dict[str, float] | None = None,
        powers_w: dict[str, float] | None = None,
    ) -> dict[str, dict[str, Any]] | None:
        """Read one frame from the active source and process all unit ROIs."""
        frame = self.read_frame()
        if frame is None:
            return None
        return self.process_frame(frame, temps_c=temps_c, powers_w=powers_w)
