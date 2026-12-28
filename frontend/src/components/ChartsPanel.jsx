import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { UNIT_IDS } from "../hooks/useTelemetry.js";

function unitStatusLabel(u) {
  if (!u) return "IDLE";
  if (u.stale) return "STALE";
  return u.status || "NORMAL";
}

const TOOLTIP_STYLE = {
  background: "rgba(247, 244, 237, 0.96)",
  border: "1px solid rgba(23, 42, 58, 0.22)",
  borderRadius: "10px",
  fontSize: 11,
  color: "#172A3A",
};

export default function ChartsPanel({
  unitsMap,
  historyByUnit,
  fftBins,
  selectedUnitId,
  manualFocusUnit,
  onSelectManualUnit,
  onCollapse,
}) {
  const unit = unitsMap[selectedUnitId];
  const status = unitStatusLabel(unit);
  const history = historyByUnit[selectedUnitId] || [];
  const tempNow = unit ? `${unit.temp_c.toFixed(1)} °C` : "—";
  const vibNow = unit ? `${unit.vib_peak_hz.toFixed(2)} Hz` : "—";
  const blinkNow = unit ? `${unit.blink_hz.toFixed(2)} Hz` : "—";

  return (
    <aside
      className="hud-card hud-telemetry-panel scroller"
      aria-label="Rack 01 telemetry and vibration FFT HUD"
    >
      <div className="panel-header">
        <h2 className="panel-title">Telemetry &amp; FFT</h2>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className="panel-meta tabular">R1 · 15 Hz</span>
          <button
            type="button"
            className="btn btn--ghost btn--xs"
            onClick={onCollapse}
            aria-label="Collapse telemetry HUD"
          >
            Hide
          </button>
        </div>
      </div>

      <div className="unit-pills" role="group" aria-label="Select Rack 01 unit to inspect">
        <button
          type="button"
          className="pill-btn"
          aria-pressed={manualFocusUnit === null}
          onClick={() => onSelectManualUnit(null)}
        >
          Auto
        </button>
        {UNIT_IDS.map((uid) => {
          const u = unitsMap[uid];
          const st = unitStatusLabel(u);
          const extra =
            st === "FAULT"
              ? " pill-btn--fault"
              : st === "WARNING"
              ? " pill-btn--warning"
              : st === "STALE"
              ? " pill-btn--stale"
              : "";
          return (
            <button
              key={uid}
              type="button"
              className={`pill-btn tabular${extra}`}
              aria-pressed={manualFocusUnit === uid}
              onClick={() => onSelectManualUnit(uid)}
            >
              {uid}
            </button>
          );
        })}
      </div>

      <div className="unit-summary-bar">
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          <strong className="tabular">{selectedUnitId}</strong>
          <span className={`status-tag status-tag--${status}`}>{status}</span>
          <span className="panel-meta tabular">
            {unit?.led_color || "—"} · {blinkNow}
          </span>
        </div>
        <span className="panel-meta">{unit?.anomaly_reason || "Waiting for stream…"}</span>
      </div>

      <div className="chart-card">
        <div className="chart-card-head">
          <h3 className="chart-title">Temperature (°C)</h3>
          <span className="chart-reading tabular">{tempNow}</span>
        </div>
        <div className="chart-box">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid stroke="rgba(23,42,58,0.12)" strokeDasharray="3 3" />
              <XAxis dataKey="t" tick={{ fill: "#384e62", fontSize: 9 }} minTickGap={22} />
              <YAxis domain={[25, 80]} tick={{ fill: "#384e62", fontSize: 9 }} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <ReferenceLine y={50} stroke="#8F6C3D" strokeDasharray="4 3" />
              <ReferenceLine y={65} stroke="#6B2638" strokeDasharray="4 3" />
              <Line
                type="monotone"
                dataKey="temp_c"
                name="Temp °C"
                stroke="#2B6782"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="chart-card">
        <div className="chart-card-head">
          <h3 className="chart-title">Vibration Peak (Hz)</h3>
          <span className="chart-reading tabular">{vibNow}</span>
        </div>
        <div className="chart-box">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid stroke="rgba(23,42,58,0.12)" strokeDasharray="3 3" />
              <XAxis dataKey="t" tick={{ fill: "#384e62", fontSize: 9 }} minTickGap={22} />
              <YAxis domain={[0, 15]} tick={{ fill: "#384e62", fontSize: 9 }} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <ReferenceLine y={6} stroke="#6B2638" strokeDasharray="4 3" />
              <ReferenceLine y={15} stroke="#8A4A5E" strokeDasharray="2 3" />
              <Line
                type="monotone"
                dataKey="vib_peak_hz"
                name="Peak Hz"
                stroke="#5F6948"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="chart-card">
        <div className="chart-card-head">
          <h3 className="chart-title">Hann-FFT Spectrum</h3>
          <span className="panel-meta tabular">0–15 Hz</span>
        </div>
        <div className="chart-box">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={fftBins} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid stroke="rgba(23,42,58,0.12)" strokeDasharray="3 3" />
              <XAxis dataKey="hz" tick={{ fill: "#384e62", fontSize: 9 }} minTickGap={18} />
              <YAxis domain={[0, 1.05]} tick={{ fill: "#384e62", fontSize: 9 }} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Area
                type="monotone"
                dataKey="mag"
                name="Norm Mag"
                stroke="#8F6C3D"
                fill="rgba(216, 195, 165, 0.52)"
                strokeWidth={1.9}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </aside>
  );
}
