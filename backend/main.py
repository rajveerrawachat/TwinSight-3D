"""FastAPI backend server for TwinSight-3D.

Runs OpenCV capture and vision processing on a dedicated daemon thread so the
asyncio event loop and 10 Hz `/ws/telemetry` broadcast stay non-blocking.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import threading
import time
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.telemetry_sim import TelemetrySimulator
from backend.vision_pipeline import (
    DEFAULT_FPS,
    NYQUIST_HZ,
    UNIT_IDS,
    RackVisionPipeline,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEMO_VIDEO = PROJECT_ROOT / "backend" / "data" / "demo_rack.mp4"
WS_PUSH_INTERVAL_S = 0.1  # 10 Hz
STALE_TIMEOUT_MS = 2000


class FaultInjectRequest(BaseModel):
    fault_type: Literal[
        "red_blink", "high_vib", "overheat", "blackout", "warning", "drop", "clear"
    ] = "red_blink"


class BurstDropRequest(BaseModel):
    count: int = Field(default=5, ge=1, le=100)


class SourceSwitchRequest(BaseModel):
    source: Literal["video_file", "webcam"]


class _VisionRuntime:
    """Owns the daemon CV thread, TelemetrySimulator, and canonical snapshot."""

    def __init__(self, video_path: Path = DEFAULT_DEMO_VIDEO) -> None:
        self.pipeline = RackVisionPipeline(video_path=video_path, fps=DEFAULT_FPS)
        self.sim = TelemetrySimulator(seed=42)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._latest_cv: dict[str, dict[str, Any]] | None = None
        self._last_capture_ms = int(time.time() * 1000)
        self._measured_fps = DEFAULT_FPS
        self._source_notice: str | None = None
        self._started_at = time.monotonic()
        self._seq = 0
        self._latest_payload: dict[str, Any] | None = None
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._started_at = time.monotonic()
        _, notice = self.pipeline.open_source("video_file")
        self._source_notice = notice
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._worker_loop, name="twinsight-vision-worker", daemon=True
        )
        self._thread.start()
        self.publish_tick()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self.pipeline.release()

    def _worker_loop(self) -> None:
        last_tick = time.monotonic()
        fps_ema = self.pipeline.fps
        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            temps, powers = self.sim.get_sensor_maps()
            cv_res = self.pipeline.step(temps_c=temps, powers_w=powers)
            now_ms = int(time.time() * 1000)
            dt = max(loop_start - last_tick, 1e-3)
            last_tick = loop_start
            fps_inst = min(120.0, 1.0 / dt)
            fps_ema = 0.85 * fps_ema + 0.15 * fps_inst

            with self._lock:
                if cv_res is not None:
                    self._latest_cv = cv_res
                self._last_capture_ms = now_ms
                self._measured_fps = round(fps_ema, 1)

            target_period = 1.0 / max(self.pipeline.fps, 5.0)
            elapsed = time.monotonic() - loop_start
            remaining = target_period - elapsed
            if remaining > 0.001:
                self._stop_event.wait(remaining)

    def switch_source(self, source: str) -> dict[str, Any]:
        active, notice = self.pipeline.open_source(source)
        with self._lock:
            self._source_notice = notice
            self._latest_cv = None
        self.publish_tick()
        return {"source": active, "notice": notice}

    def publish_tick(self) -> dict[str, Any]:
        """Build and cache the next canonical snapshot with monotonic `seq`."""
        with self._lock:
            cv_snap = self._latest_cv
            capture_ms = self._last_capture_ms
            fps_val = self._measured_fps
            source = self.pipeline.source

        units, active_alert, rail_slot, fft_bins = self.sim.fuse(cv_snap)
        skip = self.sim.consume_burst_skip()

        with self._lock:
            self._seq += 1 + skip
            seq = self._seq
            payload = {
                "seq": seq,
                "t_capture_ms": capture_ms,
                "source": source,
                "fps": fps_val,
                "units": units,
                "active_alert_unit": active_alert,
                "rail_target_slot": rail_slot,
                "fft_bins": fft_bins,
            }
            self._latest_payload = payload
            subscribers = list(self._subscribers)
        loop = self._loop
        if loop is not None and not loop.is_closed():
            for q in subscribers:
                try:
                    q.put_nowait(payload)
                except asyncio.QueueFull:
                    pass
        return payload

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=32)
        with self._lock:
            self._subscribers.add(q)
            if self._latest_payload is not None:
                q.put_nowait(self._latest_payload)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def get_latest_payload(self) -> dict[str, Any]:
        with self._lock:
            if self._latest_payload is not None:
                return self._latest_payload
        return self.publish_tick()

    def get_health(self) -> dict[str, Any]:
        summary = self.sim.status_summary()
        with self._lock:
            source = self.pipeline.source
            fps_val = self._measured_fps
            notice = self._source_notice
            uptime_s = round(time.monotonic() - self._started_at, 2)
        return {
            "status": "ok",
            "source": source,
            "source_notice": notice,
            "fps": fps_val,
            "uptime_s": uptime_s,
            "nyquist_hz": NYQUIST_HZ,
            "stale_timeout_ms": STALE_TIMEOUT_MS,
            "dropped_units": summary["dropped_units"],
            "active_faults": summary["active_faults"],
        }


runtime = _VisionRuntime()


async def _ticker_loop(rt: _VisionRuntime, stop_evt: asyncio.Event) -> None:
    while not stop_evt.is_set():
        rt.publish_tick()
        try:
            await asyncio.wait_for(stop_evt.wait(), timeout=WS_PUSH_INTERVAL_S)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    loop = asyncio.get_running_loop()
    runtime.start(loop)
    stop_evt = asyncio.Event()
    ticker_task = asyncio.create_task(_ticker_loop(runtime, stop_evt))
    try:
        yield
    finally:
        stop_evt.set()
        ticker_task.cancel()
        try:
            await ticker_task
        except asyncio.CancelledError:
            pass
        runtime.stop()


app = FastAPI(
    title="TwinSight-3D Telemetry API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    return runtime.get_health()


@app.post("/api/fault-inject/{unit_id}")
async def api_fault_inject(unit_id: str, body: FaultInjectRequest | None = None) -> dict[str, Any]:
    uid = unit_id.upper()
    if uid not in UNIT_IDS:
        raise HTTPException(status_code=404, detail=f"Unknown unit_id: {unit_id}")
    fault_type = body.fault_type if body is not None else "red_blink"
    summary = runtime.sim.inject_fault(uid, fault_type)
    runtime.publish_tick()
    return {"unit_id": uid, "fault_type": fault_type, **summary}


@app.post("/api/fault-clear")
async def api_fault_clear() -> dict[str, Any]:
    summary = runtime.sim.clear_all()
    runtime.publish_tick()
    return {"cleared": True, **summary}


@app.post("/api/burst-drop")
async def api_burst_drop(body: BurstDropRequest | None = None) -> dict[str, Any]:
    count = body.count if body is not None else 5
    pending = runtime.sim.request_burst_drop(count)
    return {"scheduled_skip": pending}


@app.post("/api/source")
async def api_source(body: SourceSwitchRequest) -> dict[str, Any]:
    return runtime.switch_source(body.source)


@app.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket) -> None:
    await websocket.accept()
    queue = runtime.subscribe()
    try:
        while True:
            payload = await queue.get()
            await websocket.send_json(payload)
    except WebSocketDisconnect:
        return
    except Exception:
        logger.debug("WebSocket client disconnected unexpectedly", exc_info=True)
        return
    finally:
        runtime.unsubscribe(queue)
