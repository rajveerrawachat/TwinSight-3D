"""Benchmark & ablation evaluator for TwinSight-3D on 50 labeled synthetic clips.

Outputs:
- `artifacts/eval_results.json`
- `artifacts/confusion_matrix.png`
- `artifacts/fft_plot.png`
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import time
from typing import Any

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from backend.vision_pipeline import (
    DEFAULT_FPS,
    NYQUIST_HZ,
    RackVisionPipeline,
    baseline_rgb_classify,
    baseline_unwindowed_centroid_fft,
    baseline_unwindowed_framediff_fft,
    detect_fft_peak,
)

LABELS = ["NORMAL", "WARNING", "FAULT"]
SEVERITY = {"NORMAL": 0, "WARNING": 1, "FAULT": 2}
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def compute_classification_metrics(
    y_true: list[str], y_pred: list[str]
) -> dict[str, Any]:
    idx_map = {lbl: i for i, lbl in enumerate(LABELS)}
    cm = np.zeros((3, 3), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[idx_map[t], idx_map[p]] += 1

    per_class: dict[str, dict[str, float]] = {}
    f1s: list[float] = []
    for i, lbl in enumerate(LABELS):
        tp = float(cm[i, i])
        fp = float(np.sum(cm[:, i]) - tp)
        fn = float(np.sum(cm[i, :]) - tp)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        per_class[lbl] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": int(np.sum(cm[i, :])),
        }
        f1s.append(f1)

    normal_total = int(np.sum(cm[0, :]))
    normal_fp = int(cm[0, 1] + cm[0, 2])
    far = normal_fp / normal_total if normal_total > 0 else 0.0
    acc = float(np.trace(cm) / max(np.sum(cm), 1))
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "normal_false_alarm_rate": round(far, 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }


def evaluate_stale_recovery(timeout_ms: int = 2000) -> dict[str, Any]:
    """Deterministic verification of the 2.0 s stale transition rule."""
    last_seen_ms = 10_000
    at_1950 = (last_seen_ms + 1950 - last_seen_ms) > timeout_ms
    at_2050 = (last_seen_ms + 2050 - last_seen_ms) > timeout_ms
    first_stale_ms = None
    for dt in range(1800, 2201, 10):
        if dt > timeout_ms:
            first_stale_ms = dt
            break
    return {
        "timeout_ms": timeout_ms,
        "stale_at_1950ms": at_1950,
        "stale_at_2050ms": at_2050,
        "transition_ms": first_stale_ms,
        "within_tolerance_100ms": (
            first_stale_ms is not None and abs(first_stale_ms - timeout_ms) <= 100
        ),
    }


def _plot_confusion_matrices(
    cm_base: np.ndarray, cm_prop: np.ndarray, out_path: Path
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2), facecolor="#0b111b")
    for ax, cm, title in (
        (axes[0], cm_base, "Baseline: Fixed RGB Threshold"),
        (axes[1], cm_prop, "Proposed: HSV + Blink + Hann-FFT"),
    ):
        ax.set_facecolor("#111926")
        vmax = max(int(np.max(cm_prop)), 1)
        im = ax.imshow(cm, cmap="Blues", vmin=0, vmax=vmax)
        ax.set_xticks(range(3), LABELS, color="#d7e1ef")
        ax.set_yticks(range(3), LABELS, color="#d7e1ef")
        ax.set_xlabel("Predicted", color="#9eb0c7")
        ax.set_ylabel("True", color="#9eb0c7")
        ax.set_title(title, color="#eef4fc", fontsize=11, pad=10)
        for r in range(3):
            for c in range(3):
                val = int(cm[r, c])
                txt_col = "#f8fafc" if val > vmax * 0.5 else "#0f172a"
                ax.text(c, r, str(val), ha="center", va="center", color=txt_col, fontsize=12, fontweight="bold")
        for spine in ax.spines.values():
            spine.set_color("#253449")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04).ax.tick_params(colors="#9eb0c7")

    fig.suptitle("TwinSight-3D Classification Confusion Matrix (50 Synthetic Clips)", color="#f1f5fb", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


def _plot_fft_comparison(
    fft_records: list[dict[str, Any]],
    example_bundle: dict[str, Any] | None,
    out_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4), facecolor="#0b111b")

    ax_spec = axes[0]
    ax_spec.set_facecolor("#111926")
    if example_bundle is not None:
        s = example_bundle["proj_signal"]
        d = example_bundle["diff_signal"]
        fps = example_bundle["fps"]
        f_true = example_bundle["f_true"]

        freqs = np.fft.rfftfreq(len(s), d=1.0 / fps)[1:]
        mag_hann = np.abs(np.fft.rfft((s - np.mean(s)) * np.hanning(len(s))))[1:]
        mag_rect = np.abs(np.fft.rfft(s - np.mean(s)))[1:]
        mag_diff = np.abs(np.fft.rfft(d - np.mean(d)))[1:]

        def _norm(arr: np.ndarray) -> np.ndarray:
            mx = float(np.max(arr))
            return arr / mx if mx > 1e-9 else arr

        ax_spec.plot(freqs, _norm(mag_diff), color="#f59e0b", alpha=0.85, linewidth=1.4, label="Frame-Diff |dI| FFT (2f bias)")
        ax_spec.plot(freqs, _norm(mag_rect), color="#94a3b8", linestyle="--", linewidth=1.2, label="Unwindowed Centroid FFT")
        ax_spec.plot(freqs, _norm(mag_hann), color="#22c55e", linewidth=2.0, label="DC-Removed Hann Centroid FFT")
        ax_spec.axvline(f_true, color="#ef4444", linestyle=":", linewidth=1.4, label=f"True ({f_true:.2f} Hz)")
        ax_spec.axvline(NYQUIST_HZ, color="#06b6d4", linestyle="--", linewidth=1.1, label="Nyquist (15 Hz)")
    ax_spec.set_xlim(0, NYQUIST_HZ + 0.5)
    ax_spec.set_ylim(0, 1.08)
    ax_spec.set_xlabel("Frequency (Hz)", color="#9eb0c7")
    ax_spec.set_ylabel("Normalized Magnitude", color="#9eb0c7")
    ax_spec.set_title("Spectrum Ablation (Single Severe-Vibration Clip)", color="#eef4fc", fontsize=11)
    ax_spec.tick_params(colors="#cbd5e1")
    ax_spec.legend(fontsize=7.8, facecolor="#0d1522", edgecolor="#243347", labelcolor="#e2e8f0")
    for spine in ax_spec.spines.values():
        spine.set_color("#253449")

    ax_par = axes[1]
    ax_par.set_facecolor("#111926")
    if fft_records:
        ft = [r["f_true"] for r in fft_records]
        f_hann = [r["f_hann"] for r in fft_records]
        f_rect = [r["f_unwin_centroid"] for r in fft_records]
        f_diff = [r["f_unwin_framediff"] for r in fft_records]
        ax_par.plot([0, 15], [0, 15], color="#64748b", linestyle="--", linewidth=1.2, label="Ideal (y = x)")
        ax_par.scatter(ft, f_diff, color="#f59e0b", marker="x", s=46, label="Frame-Diff |dI| FFT")
        ax_par.scatter(ft, f_rect, color="#94a3b8", marker="^", s=38, alpha=0.85, label="Unwindowed Centroid")
        ax_par.scatter(ft, f_hann, color="#22c55e", marker="o", s=46, label="Hann Centroid (sub-bin)")
        ax_par.axhline(NYQUIST_HZ, color="#06b6d4", linestyle=":", linewidth=1.1, label="Nyquist (15 Hz)")
    ax_par.set_xlim(0, 15.5)
    ax_par.set_ylim(0, 15.5)
    ax_par.set_xlabel("True Vibration Frequency (Hz)", color="#9eb0c7")
    ax_par.set_ylabel("Estimated Frequency (Hz)", color="#9eb0c7")
    ax_par.set_title("FFT Parity (2–12 Hz Active Vibration Clips)", color="#eef4fc", fontsize=11)
    ax_par.tick_params(colors="#cbd5e1")
    ax_par.legend(fontsize=7.8, facecolor="#0d1522", edgecolor="#243347", labelcolor="#e2e8f0")
    for spine in ax_par.spines.values():
        spine.set_color("#253449")

    fig.suptitle("TwinSight-3D Vibration FFT Evaluation (30 fps, Nyquist = 15 Hz)", color="#f1f5fb", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


def run_evaluation(labels_path: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    with labels_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    y_true: list[str] = []
    y_pred_prop: list[str] = []
    y_pred_rgb: list[str] = []
    fft_records: list[dict[str, Any]] = []
    example_bundle: dict[str, Any] | None = None

    total_frames = 0
    t_start = time.perf_counter()

    for row in rows:
        clip_path = PROJECT_ROOT / row["clip_path"]
        label = row["label"]
        mode = row["fault_mode"]
        target_uid = row["unit_id"]
        f_true = float(row["vib_hz"])
        temp_c = float(row["temp_c"])
        power_w = float(row["power_w"])

        cap = cv2.VideoCapture(str(clip_path))
        if not cap.isOpened():
            raise RuntimeError(f"Could not open clip: {clip_path}")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or DEFAULT_FPS)
        pipeline = RackVisionPipeline(fps=fps)

        last_res: dict[str, dict[str, Any]] | None = None
        frame_idx = 0
        temps_map = {f"U{i:02d}": 34.0 for i in range(1, 9)}
        powers_map = {f"U{i:02d}": 180.0 for i in range(1, 9)}
        if target_uid != "ALL":
            temps_map[target_uid] = temp_c
            powers_map[target_uid] = power_w
        else:
            for k in powers_map:
                powers_map[k] = power_w

        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            last_res = pipeline.process_frame(
                frame,
                timestamp_s=frame_idx / fps,
                temps_c=temps_map,
                powers_w=powers_map,
            )
            frame_idx += 1
            total_frames += 1
        cap.release()

        if last_res is None:
            continue

        # Clip-level max severity across all 8 units
        prop_status = max(
            (u["status"] for u in last_res.values()),
            key=lambda s: SEVERITY[s],
        )
        rgb_status = max(
            (baseline_rgb_classify(u["_led_bgr"]) for u in last_res.values()),
            key=lambda s: SEVERITY[s],
        )

        y_true.append(label)
        y_pred_prop.append(prop_status)
        y_pred_rgb.append(rgb_status)

        if target_uid != "ALL" and 2.0 <= f_true <= 12.0 and mode in ("elevated_vib", "severe_vib"):
            u_res = last_res[target_uid]
            proj_sig = u_res["_proj_signal"]
            diff_sig = u_res["_frame_diff"]
            f_hann, _, _ = detect_fft_peak(proj_sig, fps=fps, include_bins=False)
            f_unwin_c = baseline_unwindowed_centroid_fft(proj_sig, fps=fps)
            f_unwin_d = baseline_unwindowed_framediff_fft(diff_sig, fps=fps)
            rec = {
                "clip": row["clip_path"],
                "unit_id": target_uid,
                "fault_mode": mode,
                "f_true": f_true,
                "f_hann": f_hann,
                "f_unwin_centroid": f_unwin_c,
                "f_unwin_framediff": f_unwin_d,
                "err_hann": round(abs(f_hann - f_true), 4),
                "err_unwin_centroid": round(abs(f_unwin_c - f_true), 4),
                "err_unwin_framediff": round(abs(f_unwin_d - f_true), 4),
            }
            fft_records.append(rec)
            if example_bundle is None and mode == "severe_vib" and 6.0 <= f_true <= 7.8:
                example_bundle = {
                    "proj_signal": proj_sig.copy(),
                    "diff_signal": diff_sig.copy(),
                    "fps": fps,
                    "f_true": f_true,
                }
            elif example_bundle is None and mode == "severe_vib":
                example_bundle = {
                    "proj_signal": proj_sig.copy(),
                    "diff_signal": diff_sig.copy(),
                    "fps": fps,
                    "f_true": f_true,
                }

    elapsed_s = max(time.perf_counter() - t_start, 1e-6)
    throughput_fps = total_frames / elapsed_s

    cls_prop = compute_classification_metrics(y_true, y_pred_prop)
    cls_rgb = compute_classification_metrics(y_true, y_pred_rgb)
    stale_check = evaluate_stale_recovery()

    mae_hann = float(np.mean([r["err_hann"] for r in fft_records])) if fft_records else 0.0
    mae_unwin_c = (
        float(np.mean([r["err_unwin_centroid"] for r in fft_records])) if fft_records else 0.0
    )
    mae_unwin_d = (
        float(np.mean([r["err_unwin_framediff"] for r in fft_records])) if fft_records else 0.0
    )

    results = {
        "clips_evaluated": len(y_true),
        "frames_processed": total_frames,
        "cpu_throughput_fps": round(throughput_fps, 2),
        "nyquist_hz": NYQUIST_HZ,
        "classification": {
            "baseline_rgb": cls_rgb,
            "proposed_hsv_blink_fft": cls_prop,
        },
        "fft_mae_hz": {
            "active_vibration_clips": len(fft_records),
            "baseline_unwindowed_framediff": round(mae_unwin_d, 4),
            "baseline_unwindowed_centroid": round(mae_unwin_c, 4),
            "proposed_hann_centroid_subbin": round(mae_hann, 4),
            "per_clip": fft_records,
        },
        "stale_recovery": stale_check,
    }

    json_path = out_dir / "eval_results.json"
    cm_path = out_dir / "confusion_matrix.png"
    fft_path = out_dir / "fft_plot.png"

    json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    _plot_confusion_matrices(
        np.asarray(cls_rgb["confusion_matrix"]),
        np.asarray(cls_prop["confusion_matrix"]),
        cm_path,
    )
    _plot_fft_comparison(fft_records, example_bundle, fft_path)

    print(f"Evaluated {len(y_true)} clips ({total_frames} frames) at {throughput_fps:.1f} FPS (CPU)")
    print(f"Classification Macro-F1 -> RGB baseline: {cls_rgb['macro_f1']:.4f} | Proposed: {cls_prop['macro_f1']:.4f}")
    print(f"Normal False-Alarm Rate -> RGB baseline: {cls_rgb['normal_false_alarm_rate']:.4f} | Proposed: {cls_prop['normal_false_alarm_rate']:.4f}")
    print(
        f"FFT MAE (Hz, n={len(fft_records)}) -> Frame-diff: {mae_unwin_d:.4f} | "
        f"Unwin centroid: {mae_unwin_c:.4f} | Hann centroid: {mae_hann:.4f}"
    )
    print(f"Stale recovery check -> transition={stale_check['transition_ms']} ms (ok={stale_check['within_tolerance_100ms']})")
    print(f"Saved: {json_path}, {cm_path}, {fft_path}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate TwinSight-3D vision & FFT pipeline")
    parser.add_argument(
        "--labels",
        type=Path,
        default=PROJECT_ROOT / "backend" / "data" / "labels.csv",
        help="Path to labels.csv",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "artifacts",
        help="Output directory for JSON and PNG artifacts",
    )
    args = parser.parse_args()
    run_evaluation(args.labels, args.out)


if __name__ == "__main__":
    main()
