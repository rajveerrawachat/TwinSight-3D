import { useEffect, useState } from "react";
import ChartsPanel from "./components/ChartsPanel.jsx";
import RackScene from "./components/RackScene.jsx";
import ReplayLog from "./components/ReplayLog.jsx";
import SceneErrorBoundary from "./components/SceneErrorBoundary.jsx";
import { useTelemetry } from "./hooks/useTelemetry.js";

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined"
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false
  );
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = (e) => setReduced(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return reduced;
}

export default function App() {
  const telemetry = useTelemetry();
  const reducedMotion = usePrefersReducedMotion();
  const [manualFocusUnit, setManualFocusUnit] = useState(null);
  const [cameraPreset, setCameraPreset] = useState("overview");
  const [resetCounter, setResetCounter] = useState(0);
  const [hudVisible, setHudVisible] = useState(true);
  const [showTelemetry, setShowTelemetry] = useState(true);
  const [showControls, setShowControls] = useState(true);
  const [showPowerFlow, setShowPowerFlow] = useState(true);
  const [showDataFlow, setShowDataFlow] = useState(true);

  useEffect(() => {
    const onKeyDown = (e) => {
      const tag = e.target?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (e.key === "h" || e.key === "H") {
        setHudVisible((v) => !v);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const selectedUnitId = manualFocusUnit || telemetry.activeAlertUnit || "U01";
  const targetSlot = manualFocusUnit
    ? Number.parseInt(manualFocusUnit.slice(1), 10)
    : telemetry.railTargetSlot;

  const liveUnits = Object.values(telemetry.unitsMap);
  const staleCount = liveUnits.filter((u) => u.stale).length;
  const r1PowerW = liveUnits.reduce((sum, u) => sum + (u?.power_w || 0), 0);
  const clusterKw = ((r1PowerW * 2.6) / 1000).toFixed(2);
  const dataPktRate = telemetry.connectionState === "LIVE" ? `${(10 * 3).toFixed(0)} pkt/s` : "0 pkt/s";

  const connBadgeClass =
    telemetry.connectionState === "LIVE" ? "badge badge--live" : "badge badge--reconnecting";

  const selectPreset = (preset) => {
    setCameraPreset(preset);
    setResetCounter((c) => c + 1);
  };

  return (
    <div className="viewport-stage">
      <a href="#hud-main" className="skip-link visually-hidden">
        Skip to HUD controls
      </a>

      <div className="scene-fullscreen">
        <SceneErrorBoundary>
          <RackScene
            unitsMap={telemetry.unitsMap}
            targetSlot={targetSlot}
            focusedUnitId={selectedUnitId}
            onSelectUnit={(uid) => setManualFocusUnit(uid)}
            cameraPreset={cameraPreset}
            resetCounter={resetCounter}
            reducedMotion={reducedMotion}
            showPowerFlow={showPowerFlow}
            showDataFlow={showDataFlow}
          />
        </SceneErrorBoundary>
      </div>

      {!hudVisible ? (
        <button
          type="button"
          className="btn hud-card hud-restore-btn"
          onClick={() => setHudVisible(true)}
        >
          Show HUD (H)
        </button>
      ) : (
        <div id="hud-main" className="hud-layer" tabIndex={-1}>
          {/* Top Floating Glass Bar */}
          <header className="hud-card hud-top">
            <div className="brand-group">
              <h1 className="brand-title">TwinSight-3D</h1>
              <p className="brand-sub">Interconnected Rack Digital Twin</p>
            </div>

            <div className="hud-kpi-inline" role="region" aria-label="Live telemetry KPIs">
              <span className="hud-kpi-chip tabular">
                <span className="hud-kpi-chip-label">FPS</span>
                <span className="hud-kpi-chip-val">{telemetry.fps.toFixed(1)}</span>
              </span>
              <span className="hud-kpi-chip tabular">
                <span className="hud-kpi-chip-label">Lat</span>
                <span className="hud-kpi-chip-val">
                  {telemetry.latencyStats.p50}/{telemetry.latencyStats.p95}ms
                </span>
              </span>
              <span className="hud-kpi-chip tabular">
                <span className="hud-kpi-chip-label">Drop</span>
                <span className={`hud-kpi-chip-val${telemetry.droppedCount > 0 ? " val--warn" : ""}`}>
                  {telemetry.droppedCount}
                </span>
              </span>
              <span className="hud-kpi-chip tabular">
                <span className="hud-kpi-chip-label">Stale</span>
                <span className={`hud-kpi-chip-val${staleCount > 0 ? " val--stale" : ""}`}>
                  {staleCount}
                </span>
              </span>
              <span className="hud-kpi-chip tabular">
                <span className="hud-kpi-chip-label">Alert</span>
                <span className={`hud-kpi-chip-val${telemetry.activeAlertUnit ? " val--fault" : ""}`}>
                  {telemetry.activeAlertUnit || "NONE"}
                </span>
              </span>
            </div>

            <div className="header-badges">
              <span className={connBadgeClass} aria-live="polite">
                <span className="status-dot" aria-hidden="true" />
                {telemetry.connectionState}
              </span>
              <span className="badge tabular">SRC: {telemetry.source}</span>
              <span className="badge badge--nyquist tabular">Nyquist 15 Hz</span>
              <button
                type="button"
                className="btn btn--ghost btn--xs"
                onClick={() => setHudVisible(false)}
                aria-label="Hide all HUD overlays (shortcut H)"
              >
                Hide HUD
              </button>
            </div>
          </header>

          {/* Left Glass HUD Column */}
          <main className="hud-left">
            <div className="hud-card hud-rail-badge">
              <span className="hud-eyebrow">Shared Bus &amp; R1 Target</span>
              <div className="hud-rail-target tabular">
                <span>R1 · U{String(targetSlot).padStart(2, "0")}</span>
                <span className="panel-meta">
                  {manualFocusUnit ? "MANUAL" : "AUTO"}
                </span>
              </div>
              <div className="hud-bus-stats">
                <div className="bus-stat-pill">
                  <span className="hud-eyebrow">Power Bus (Est)</span>
                  <span className="tabular val--power" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
                    {clusterKw} kW
                  </span>
                </div>
                <div className="bus-stat-pill">
                  <span className="hud-eyebrow">Data Bus (Est)</span>
                  <span className="tabular val--data" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
                    {dataPktRate}
                  </span>
                </div>
              </div>
              <span className="hud-hint">
                R1 live OpenCV · R2/R3 simulated peers · H toggles HUD
              </span>
            </div>

            {showControls ? (
              <ReplayLog
                alerts={telemetry.alerts}
                source={telemetry.source}
                sourceNotice={telemetry.sourceNotice}
                droppedU02={telemetry.droppedU02}
                showPowerFlow={showPowerFlow}
                showDataFlow={showDataFlow}
                cameraPreset={cameraPreset}
                onTogglePowerFlow={() => setShowPowerFlow((v) => !v)}
                onToggleDataFlow={() => setShowDataFlow((v) => !v)}
                onSelectCameraPreset={selectPreset}
                onInjectFault={telemetry.injectFault}
                onClearAll={telemetry.clearAllFaults}
                onBurstDrop={telemetry.triggerBurstDrop}
                onSwitchSource={telemetry.switchSource}
                onFocusUnit={(uid) => setManualFocusUnit(uid)}
                onCollapse={() => setShowControls(false)}
              />
            ) : (
              <button
                type="button"
                className="btn hud-card"
                style={{ width: "fit-content" }}
                onClick={() => setShowControls(true)}
              >
                Controls &amp; Alerts ({telemetry.alerts.length})
              </button>
            )}
          </main>

          {/* Right Glass Telemetry Column */}
          <div className="hud-right">
            {showTelemetry ? (
              <ChartsPanel
                unitsMap={telemetry.unitsMap}
                historyByUnit={telemetry.historyByUnit}
                fftBins={telemetry.fftBins}
                selectedUnitId={selectedUnitId}
                manualFocusUnit={manualFocusUnit}
                onSelectManualUnit={setManualFocusUnit}
                onCollapse={() => setShowTelemetry(false)}
              />
            ) : (
              <button
                type="button"
                className="btn hud-card"
                onClick={() => setShowTelemetry(true)}
              >
                Telemetry &amp; FFT
              </button>
            )}
          </div>

          {/* Bottom-Center Glass Legend & Bus Key */}
          <div className="hud-card hud-bottom-strip">
            <span className="legend-chip">
              <span className="status-dot" style={{ color: "#7C8464" }} aria-hidden="true" />
              NORMAL
            </span>
            <span className="legend-chip">
              <span className="status-dot" style={{ color: "#8F6C3D" }} aria-hidden="true" />
              WARNING
            </span>
            <span className="legend-chip">
              <span className="status-dot" style={{ color: "#6B2638" }} aria-hidden="true" />
              FAULT
            </span>
            <span className="legend-chip">
              <span className="status-dot" style={{ color: "#8A4A5E" }} aria-hidden="true" />
              STALE
            </span>
            <span className="legend-chip">
              <span className="bus-line-swatch" style={{ color: "#2B6782" }} aria-hidden="true" />
              DATA BUS
            </span>
            <span className="legend-chip">
              <span className="bus-line-swatch" style={{ color: "#8F6C3D" }} aria-hidden="true" />
              POWER BUS
            </span>
            <span className="nyquist-note">30 fps · 15 Hz Nyquist · HFR-scalable</span>
          </div>
        </div>
      )}
    </div>
  );
}
