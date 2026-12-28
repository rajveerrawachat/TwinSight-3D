import { useState } from "react";
import { UNIT_IDS } from "../hooks/useTelemetry.js";

const FAULT_OPTIONS = [
  { value: "red_blink", label: "Red Rapid Blink" },
  { value: "high_vib", label: "High Vibration (9.4 Hz)" },
  { value: "overheat", label: "Overheat (74.6 C)" },
  { value: "blackout", label: "Sustained Blackout" },
  { value: "warning", label: "Warning (1.3 Hz)" },
];

export default function ReplayLog({
  alerts,
  source,
  sourceNotice,
  droppedU02,
  showPowerFlow,
  showDataFlow,
  cameraPreset,
  onTogglePowerFlow,
  onToggleDataFlow,
  onSelectCameraPreset,
  onInjectFault,
  onClearAll,
  onBurstDrop,
  onSwitchSource,
  onFocusUnit,
  onCollapse,
}) {
  const [customUnit, setCustomUnit] = useState("U06");
  const [customFault, setCustomFault] = useState("red_blink");
  const [showCustom, setShowCustom] = useState(false);

  return (
    <section
      className="hud-card hud-controls-panel"
      aria-label="Controls, bus simulation toggles, and alert replay log"
    >
      <div className="panel-header">
        <h2 className="panel-title">Controls &amp; Alerts</h2>
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <button
            type="button"
            className="btn btn--ghost btn--xs"
            aria-expanded={showCustom}
            onClick={() => setShowCustom((v) => !v)}
          >
            {showCustom ? "Less" : "Custom"}
          </button>
          <button
            type="button"
            className="btn btn--ghost btn--xs"
            onClick={onCollapse}
            aria-label="Collapse controls HUD"
          >
            Hide
          </button>
        </div>
      </div>

      {/* Bus Flow & Camera Presets */}
      <div className="controls-row" role="group" aria-label="Bus flow simulation">
        <button
          type="button"
          className="btn btn--sand"
          aria-pressed={showPowerFlow}
          onClick={onTogglePowerFlow}
        >
          Power Flow
        </button>
        <button
          type="button"
          className="btn btn--sky"
          aria-pressed={showDataFlow}
          onClick={onToggleDataFlow}
        >
          Data Flow
        </button>
        <button
          type="button"
          className="btn pill-btn"
          aria-pressed={cameraPreset === "overview"}
          onClick={() => onSelectCameraPreset("overview")}
        >
          Bus Overview
        </button>
        <button
          type="button"
          className="btn pill-btn"
          aria-pressed={cameraPreset === "r1"}
          onClick={() => onSelectCameraPreset("r1")}
        >
          Focus R1
        </button>
      </div>

      {/* Fault & Drop Injection */}
      <div className="controls-row">
        <button
          type="button"
          className="btn btn--danger"
          onClick={() => onInjectFault("U06", "red_blink")}
        >
          Inject Fault (U06)
        </button>

        <button
          type="button"
          className="btn btn--pink"
          aria-pressed={droppedU02}
          onClick={() => onInjectFault("U02", "drop")}
        >
          {droppedU02 ? "Resume U02" : "Drop U02"}
        </button>

        <button type="button" className="btn btn--sand" onClick={() => onBurstDrop(5)}>
          Burst Drop (5)
        </button>

        <button type="button" className="btn btn--ghost" onClick={onClearAll}>
          Clear All
        </button>
      </div>

      <div className="controls-source-row" role="group" aria-label="Video source">
        <button
          type="button"
          className="btn pill-btn"
          aria-pressed={source === "video_file"}
          onClick={() => onSwitchSource("video_file")}
        >
          Demo Video
        </button>
        <button
          type="button"
          className="btn pill-btn"
          aria-pressed={source === "webcam"}
          onClick={() => onSwitchSource("webcam")}
        >
          Webcam 0
        </button>
      </div>

      {showCustom && (
        <div className="controls-custom">
          <div className="field-group" style={{ width: "68px" }}>
            <label htmlFor="custom-unit-select" className="field-label">
              Unit
            </label>
            <select
              id="custom-unit-select"
              className="select-input tabular"
              value={customUnit}
              onChange={(e) => setCustomUnit(e.target.value)}
            >
              {UNIT_IDS.map((uid) => (
                <option key={uid} value={uid}>
                  {uid}
                </option>
              ))}
            </select>
          </div>

          <div className="field-group" style={{ flex: 1, minWidth: 112 }}>
            <label htmlFor="custom-fault-select" className="field-label">
              Mode
            </label>
            <select
              id="custom-fault-select"
              className="select-input"
              value={customFault}
              onChange={(e) => setCustomFault(e.target.value)}
            >
              {FAULT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="btn"
            style={{ width: "100%" }}
            onClick={() => onInjectFault(customUnit, customFault)}
          >
            Apply to {customUnit}
          </button>
        </div>
      )}

      {sourceNotice && (
        <div className="notice-bar" role="status">
          {sourceNotice}
        </div>
      )}

      <div className="hud-eyebrow" style={{ marginTop: 2 }}>
        Alert Replay Log (Last 30 s)
      </div>

      {alerts.length === 0 ? (
        <p className="empty-state" aria-live="polite">
          No alert transitions in the last 30 s.
        </p>
      ) : (
        <ul className="alert-list scroller" aria-live="polite" aria-label="Recent alert transitions">
          {alerts.map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                className="alert-row-btn"
                onClick={() => onFocusUnit(entry.unitId)}
              >
                <span className="alert-row-head">
                  <span className="tabular" style={{ color: "#2B6782" }}>
                    {entry.timeLabel}
                  </span>
                  <strong className="tabular">{entry.unitId}</strong>
                  <span className={`status-tag status-tag--${entry.status}`}>{entry.status}</span>
                </span>
                <span className="alert-reason">{entry.reason}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
