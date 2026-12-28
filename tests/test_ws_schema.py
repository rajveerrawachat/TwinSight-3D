"""Integration tests for FastAPI REST endpoints, WS schema, drops, and stale timing."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.eval_detector import evaluate_stale_recovery
from backend.main import app


REQUIRED_TOP_KEYS = {
    "seq",
    "t_capture_ms",
    "source",
    "fps",
    "units",
    "active_alert_unit",
    "rail_target_slot",
    "fft_bins",
}

REQUIRED_UNIT_KEYS = {
    "unit_id",
    "slot",
    "status",
    "led_color",
    "blink_hz",
    "vib_peak_hz",
    "vib_energy",
    "temp_c",
    "power_w",
    "humidity_pct",
    "stale",
    "anomaly_reason",
}


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["nyquist_hz"] == 15.0
        assert isinstance(data["fps"], (int, float))
        assert data["source"] in ("video_file", "webcam", "sim_fallback")


def test_ws_telemetry_schema_and_fault_inject() -> None:
    with TestClient(app) as client:
        clear = client.post("/api/fault-clear")
        assert clear.status_code == 200

        with client.websocket_connect("/ws/telemetry") as ws:
            msg = ws.receive_json()
            assert REQUIRED_TOP_KEYS.issubset(msg.keys())
            assert isinstance(msg["seq"], int)
            assert isinstance(msg["t_capture_ms"], int)
            assert len(msg["units"]) == 8
            for u in msg["units"]:
                assert REQUIRED_UNIT_KEYS.issubset(u.keys())
                assert u["status"] in ("NORMAL", "WARNING", "FAULT")
                assert 1 <= u["slot"] <= 8
                assert u["stale"] is False

            # Inject FAULT on U06
            inj = client.post("/api/fault-inject/U06", json={"fault_type": "red_blink"})
            assert inj.status_code == 200

            fault_msg = None
            for _ in range(6):
                cand = ws.receive_json()
                u6_cand = next((u for u in cand["units"] if u["unit_id"] == "U06"), None)
                if u6_cand and u6_cand["status"] == "FAULT":
                    fault_msg = cand
                    break
            assert fault_msg is not None
            u6 = next(u for u in fault_msg["units"] if u["unit_id"] == "U06")
            assert u6["status"] == "FAULT"
            assert u6["led_color"] == "RED"
            assert fault_msg["rail_target_slot"] == 6
            assert fault_msg["active_alert_unit"] == "U06"

            # Clear restores cleanly
            client.post("/api/fault-clear")


def test_invalid_unit_and_fault_type_rejected() -> None:
    with TestClient(app) as client:
        bad_unit = client.post("/api/fault-inject/U99", json={"fault_type": "red_blink"})
        assert bad_unit.status_code == 404
        bad_type = client.post("/api/fault-inject/U01", json={"fault_type": "explode"})
        assert bad_type.status_code == 422


def test_unit_drop_and_burst_seq_gap() -> None:
    with TestClient(app) as client:
        client.post("/api/fault-clear")
        with client.websocket_connect("/ws/telemetry") as ws:
            first = ws.receive_json()
            seq0 = first["seq"]

            # Drop U02
            resp = client.post("/api/fault-inject/U02", json={"fault_type": "drop"})
            assert resp.status_code == 200
            dropped_msg = None
            for _ in range(6):
                cand = ws.receive_json()
                if "U02" not in [u["unit_id"] for u in cand["units"]]:
                    dropped_msg = cand
                    break
            assert dropped_msg is not None
            unit_ids = [u["unit_id"] for u in dropped_msg["units"]]
            assert "U02" not in unit_ids
            assert len(unit_ids) == 7

            # Schedule burst drop of 5 packets
            burst = client.post("/api/burst-drop", json={"count": 5})
            assert burst.status_code == 200
            prev_seq = dropped_msg["seq"]
            saw_gap = False
            for _ in range(5):
                nxt = ws.receive_json()
                if nxt["seq"] - prev_seq >= 6:
                    saw_gap = True
                    break
                prev_seq = nxt["seq"]
            assert saw_gap is True
            assert prev_seq >= seq0

            client.post("/api/fault-clear")


def test_stale_transition_deterministic_2s() -> None:
    result = evaluate_stale_recovery(timeout_ms=2000)
    assert result["stale_at_1950ms"] is False
    assert result["stale_at_2050ms"] is True
    assert result["within_tolerance_100ms"] is True
