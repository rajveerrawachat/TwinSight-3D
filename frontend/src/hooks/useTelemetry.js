import { useCallback, useEffect, useRef, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const WS_URL = import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000/ws/telemetry";

export const UNIT_IDS = ["U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08"];
export const STALE_TIMEOUT_MS = 2000;
const HISTORY_CAP = 60;
const LATENCY_CAP = 100;
const ALERT_WINDOW_MS = 30_000;
const MAX_ALERTS = 30;
const RECONNECT_DELAY_MS = 1500;

function percentile(sorted, p) {
  if (sorted.length === 0) return 0;
  const idx = Math.min(
    sorted.length - 1,
    Math.max(0, Math.ceil((p / 100) * sorted.length) - 1)
  );
  return sorted[idx];
}

function formatTime(tsMs) {
  const d = new Date(tsMs);
  return d.toLocaleTimeString([], {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function useTelemetry() {
  const [connectionState, setConnectionState] = useState("CONNECTING");
  const [source, setSource] = useState("video_file");
  const [sourceNotice, setSourceNotice] = useState(null);
  const [fps, setFps] = useState(0);
  const [seq, setSeq] = useState(0);
  const [droppedCount, setDroppedCount] = useState(0);
  const [latencyStats, setLatencyStats] = useState({ p50: 0, p95: 0, last: 0 });
  const [unitsMap, setUnitsMap] = useState({});
  const [historyByUnit, setHistoryByUnit] = useState({});
  const [fftBins, setFftBins] = useState([]);
  const [activeAlertUnit, setActiveAlertUnit] = useState(null);
  const [railTargetSlot, setRailTargetSlot] = useState(1);
  const [alerts, setAlerts] = useState([]);
  const [droppedU02, setDroppedU02] = useState(false);

  const lastSeqRef = useRef(null);
  const lastSeenRef = useRef({});
  const prevStatusRef = useRef({});
  const latencySamplesRef = useRef([]);

  const pushAlert = useCallback((entry) => {
    const now = Date.now();
    setAlerts((prev) => {
      const fresh = prev.filter((item) => now - item.tsMs <= ALERT_WINDOW_MS);
      return [entry, ...fresh].slice(0, MAX_ALERTS);
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    let ws = null;
    let reconnectTimer = null;

    const connect = () => {
      if (cancelled) return;
      setConnectionState((cur) => (cur === "LIVE" ? "RECONNECTING" : cur));
      ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        setConnectionState("LIVE");
      };

      ws.onmessage = (event) => {
        if (cancelled) return;
        let msg;
        try {
          msg = JSON.parse(event.data);
        } catch {
          return;
        }
        const now = Date.now();

        if (typeof msg.seq === "number") {
          if (lastSeqRef.current !== null && msg.seq > lastSeqRef.current + 1) {
            const gap = msg.seq - lastSeqRef.current - 1;
            setDroppedCount((c) => c + gap);
          }
          lastSeqRef.current = msg.seq;
          setSeq(msg.seq);
        }

        if (typeof msg.t_capture_ms === "number") {
          const sampleMs = Math.max(0, now - msg.t_capture_ms);
          const buf = latencySamplesRef.current;
          buf.push(sampleMs);
          if (buf.length > LATENCY_CAP) buf.shift();
          const sorted = [...buf].sort((a, b) => a - b);
          setLatencyStats({
            p50: Math.round(percentile(sorted, 50)),
            p95: Math.round(percentile(sorted, 95)),
            last: Math.round(sampleMs),
          });
        }

        if (msg.source) setSource(msg.source);
        if (typeof msg.fps === "number") setFps(msg.fps);
        setActiveAlertUnit(msg.active_alert_unit ?? null);
        if (typeof msg.rail_target_slot === "number") {
          setRailTargetSlot(msg.rail_target_slot);
        }
        if (Array.isArray(msg.fft_bins)) {
          setFftBins(msg.fft_bins);
        }

        if (Array.isArray(msg.units)) {
          const incomingIds = new Set();
          const nextMapPatch = {};
          const nextHistoryPatch = {};

          for (const u of msg.units) {
            incomingIds.add(u.unit_id);
            lastSeenRef.current[u.unit_id] = now;
            nextMapPatch[u.unit_id] = { ...u, stale: false, lastSeenMs: now };

            const prevState = prevStatusRef.current[u.unit_id];
            if (prevState !== u.status) {
              if (u.status !== "NORMAL" || (prevState && prevState !== "NORMAL")) {
                pushAlert({
                  id: `${now}-${u.unit_id}-${u.status}`,
                  tsMs: now,
                  timeLabel: formatTime(now),
                  unitId: u.unit_id,
                  status: u.status,
                  reason: u.anomaly_reason || `Transitioned to ${u.status}`,
                });
              }
              prevStatusRef.current[u.unit_id] = u.status;
            }

            nextHistoryPatch[u.unit_id] = {
              t: formatTime(now).slice(3),
              temp_c: u.temp_c,
              vib_peak_hz: u.vib_peak_hz,
              vib_energy: u.vib_energy,
              blink_hz: u.blink_hz,
            };
          }

          setUnitsMap((prev) => ({ ...prev, ...nextMapPatch }));
          setHistoryByUnit((prev) => {
            const updated = { ...prev };
            for (const uid of incomingIds) {
              const cur = updated[uid] || [];
              updated[uid] = [...cur.slice(-(HISTORY_CAP - 1)), nextHistoryPatch[uid]];
            }
            return updated;
          });
        }
      };

      ws.onerror = () => {
        if (!cancelled && ws) {
          ws.close();
        }
      };

      ws.onclose = () => {
        if (cancelled) return;
        setConnectionState("RECONNECTING");
        reconnectTimer = window.setTimeout(connect, RECONNECT_DELAY_MS);
      };
    };

    connect();

    const staleTimer = window.setInterval(() => {
      if (cancelled) return;
      const now = Date.now();
      setUnitsMap((prev) => {
        let changed = false;
        const next = { ...prev };
        for (const uid of Object.keys(next)) {
          const seen = lastSeenRef.current[uid];
          if (typeof seen === "number") {
            const isStale = now - seen > STALE_TIMEOUT_MS;
            if (isStale && !next[uid].stale) {
              next[uid] = {
                ...next[uid],
                stale: true,
                anomaly_reason: `No packet received for >${(STALE_TIMEOUT_MS / 1000).toFixed(1)} s`,
              };
              if (prevStatusRef.current[uid] !== "STALE") {
                pushAlert({
                  id: `${now}-${uid}-STALE`,
                  tsMs: now,
                  timeLabel: formatTime(now),
                  unitId: uid,
                  status: "STALE",
                  reason: "Packet timeout (>2.0 s) — holding last state",
                });
                prevStatusRef.current[uid] = "STALE";
              }
              changed = true;
            }
          }
        }
        return changed ? next : prev;
      });
      setAlerts((prev) => {
        const fresh = prev.filter((item) => now - item.tsMs <= ALERT_WINDOW_MS);
        return fresh.length === prev.length ? prev : fresh;
      });
    }, 250);

    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      window.clearInterval(staleTimer);
      if (ws) {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onerror = null;
        ws.onclose = null;
        ws.close();
      }
    };
  }, [pushAlert]);

  const injectFault = useCallback(async (unitId, faultType = "red_blink") => {
    const res = await fetch(`${API_BASE}/api/fault-inject/${unitId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fault_type: faultType }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    if (Array.isArray(data.dropped_units)) {
      setDroppedU02(data.dropped_units.includes("U02"));
    }
    return data;
  }, []);

  const clearAllFaults = useCallback(async () => {
    const res = await fetch(`${API_BASE}/api/fault-clear`, { method: "POST" });
    if (res.ok) {
      setDroppedU02(false);
    }
  }, []);

  const triggerBurstDrop = useCallback(async (count = 5) => {
    await fetch(`${API_BASE}/api/burst-drop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ count }),
    });
  }, []);

  const switchSource = useCallback(async (targetSource) => {
    const res = await fetch(`${API_BASE}/api/source`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: targetSource }),
    });
    if (!res.ok) return;
    const data = await res.json();
    setSource(data.source || targetSource);
    setSourceNotice(data.notice || null);
  }, []);

  return {
    connectionState,
    source,
    sourceNotice,
    fps,
    seq,
    droppedCount,
    latencyStats,
    unitsMap,
    historyByUnit,
    fftBins,
    activeAlertUnit,
    railTargetSlot,
    alerts,
    droppedU02,
    injectFault,
    clearAllFaults,
    triggerBurstDrop,
    switchSource,
  };
}
