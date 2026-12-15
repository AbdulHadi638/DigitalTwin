"""FastAPI - the single application backend of the digital twin.

    python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
HTTP for data + control, WebSocket /ws/live for real-time telemetry/events.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import config as C
from . import electrical, storage
from .ingest import pipeline
from .ingest.mqtt_subscriber import link
from .ledger import batcher, ipfs, verify
from .ledger.chain import chain
from .ml import predictor
from .security import device_auth, lab, tamper_demo

STARTED = time.time()
_clients: set[WebSocket] = set()
_loop: asyncio.AbstractEventLoop | None = None
_stop = threading.Event()
_state = {"bootstrapping": False, "last_verify": None, "cmd_seq_file": C.STATE / "cmd_seq.json"}


def broadcast(kind: str, payload) -> None:
    if _loop is None or not _clients:
        return
    text = json.dumps({"type": kind, "data": payload}, default=str)

    async def _send():
        dead = []
        for ws in list(_clients):
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            _clients.discard(ws)
    asyncio.run_coroutine_threadsafe(_send(), _loop)


def _watchdog():
    """Device liveness, periodic health push, auto-training of the electrical model."""
    last_train_try = 0
    while not _stop.is_set():
        ds = pipeline.device_state
        if ds["online"] and ds["last_seen"] and time.time() - ds["last_seen"] > 12:
            ds["online"] = False
            broadcast("event", storage.log_event("device", "warning", "No telemetry for 12 s - device marked offline"))
        broadcast("health", health_snapshot(light=True))
        if time.time() - last_train_try > 60 and not predictor.status()["electrical_model"]:
            last_train_try = time.time()
            rows = [r for r in storage.read_rows() if r["electrical_source"] == "backend_virtual" and r["fault_injected"] == "0"]
            if len(rows) >= 30:
                from .ml.train import train_all
                train_all()
                broadcast("event", storage.log_event("ml", "success", "Electrical-profile Isolation Forest trained automatically (30+ virtual readings)"))
        _stop.wait(3)


def _bootstrap_if_needed():
    if C.READINGS_CSV.exists():
        pipeline.ready.set()
        return
    _state["bootstrapping"] = True
    try:
        from .bootstrap import run
        run()
        broadcast("event", storage.log_event("system", "success", "First run: historical captures imported, ML trained, EDA generated"))
    finally:
        _state["bootstrapping"] = False
        pipeline.ready.set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _loop
    _loop = asyncio.get_running_loop()
    pipeline.set_broadcaster(broadcast)
    pipeline.link_ref = link
    batcher.on_change(lambda kind, e: broadcast(kind, e))
    link.start()
    threading.Thread(target=_bootstrap_if_needed, daemon=True).start()
    threading.Thread(target=batcher.worker, args=(_stop,), daemon=True).start()
    threading.Thread(target=_watchdog, daemon=True).start()
    storage.log_event("system", "info", "FastAPI backend started")
    yield
    _stop.set()
    link.stop()


app = FastAPI(title="Blockchain Digital Twin - Machine Health", version="2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/reports", StaticFiles(directory=C.REPORTS), name="reports")


# ------------------------------------------------------------------ helpers
_NUM = {"seq", "ts_ms", "temp_C", "humidity_pct", "sound", "sound_avg", "load_state", "label", "edge_ready", "edge_flag",
        "edge_score", "pot_resistance_ohm", "busV", "current_mA", "power_mW", "fault_injected", "ml_score", "ml_flag",
        "elec_ml_score", "elec_ml_flag", "batch_id"}


def _typed(r: dict) -> dict:
    out = {}
    for k, v in r.items():
        if k in _NUM:
            try:
                out[k] = float(v) if v not in ("", None) else None
                if out[k] is not None and out[k].is_integer() and k not in ("temp_C", "humidity_pct", "edge_score"):
                    out[k] = int(out[k])
            except ValueError:
                out[k] = None
        else:
            out[k] = v
    return out


def health_snapshot(light: bool = False) -> dict:
    ds = pipeline.device_state
    snap = {
        "api": True, "uptime_s": round(time.time() - STARTED),
        "mqtt": link.connected, "broker": link.broker,
        "device_online": bool(ds["online"]), "device_transport": ds["transport"],
        "ipfs": ipfs.mode(), "chain": chain.online,
        "models": predictor.status(), "bootstrapping": _state["bootstrapping"],
        "accepted": pipeline.stats["accepted"], "rejected": pipeline.stats["rejected"],
        "pending_records": batcher.pending_count(),
    }
    if not light:
        snap["chain_detail"] = chain.status()
    return snap


# ------------------------------------------------------------------ system
@app.get("/api/health")
def api_health():
    return health_snapshot()


@app.get("/api/overview")
def api_overview():
    rows = storage.read_rows()
    led = batcher.load_ledger()
    live = [r for r in rows if r["transport"] != "historical_import"]
    recent = live[-150:]
    return {
        "records": len(rows), "live_records": len(live),
        "sessions": len({r["session_id"] for r in rows}),
        "edge_anomalies_recent": sum(r["edge_flag"] == "1" for r in recent),
        "ml_anomalies_recent": sum(r["ml_flag"] == "1" for r in recent),
        "labels": sum(r["label"] == "1" for r in rows),
        "batches": len(led["batches"]), "anchored": sum(b["anchored"] for b in led["batches"]),
        "pending_records": batcher.pending_count(),
        "latest": pipeline.latest["record"], "device": pipeline.device_state,
        "electrical": electrical.get_profile(), "stats": pipeline.stats,
        "last_verify": _state["last_verify"], "health": health_snapshot(light=True),
    }


@app.get("/api/events")
def api_events(limit: int = 80):
    return storage.recent_events(limit)


# ------------------------------------------------------------------ data
@app.get("/api/readings")
def api_readings(limit: int = Query(300, le=5000), session: str | None = None):
    rows = storage.read_rows()
    if session:
        rows = [r for r in rows if r["session_id"] == session]
    return [_typed(r) for r in rows[-limit:]]


@app.get("/api/sessions")
def api_sessions():
    meta = json.loads((C.DATA / "sessions.json").read_text()) if (C.DATA / "sessions.json").exists() else {}
    out = {}
    for r in storage.read_rows():
        s = out.setdefault(r["session_id"], {"session_id": r["session_id"], "readings": 0, "transport": r["transport"],
                                             "first_ts": int(r["ts_ms"]), "last_ts": int(r["ts_ms"]), "labels": 0,
                                             "edge_flags": 0, "ml_flags": 0, "started": r["received_at"]})
        s["readings"] += 1
        s["last_ts"] = int(r["ts_ms"])
        s["labels"] += r["label"] == "1"
        s["edge_flags"] += r["edge_flag"] == "1"
        s["ml_flags"] += r["ml_flag"] == "1"
    for sid, s in out.items():
        s["duration_s"] = round((s["last_ts"] - s["first_ts"]) / 1000, 1)
        s.update(meta.get(sid, {"role": "live", "description": "Live session from the ESP32 (one boot = one session)"}))
    return list(out.values())


@app.get("/api/latest")
def api_latest():
    return pipeline.latest["record"] or {}


# ------------------------------------------------------------------ virtual potentiometer
@app.get("/api/electrical")
def api_electrical():
    p = electrical.get_profile()
    return {**p, "preview_on": electrical.compute(1, p["pot_resistance_ohm"], p["fault_injected"]),
            "supply_V": C.SUPPLY_V, "series_R": C.SERIES_R_OHM, "range": [C.POT_MIN_OHM, C.POT_MAX_OHM],
            "source": "backend_virtual (software-emulated; INA219 not operational)"}


@app.post("/api/electrical")
def api_set_electrical(body: dict = Body(...)):
    try:
        p = electrical.set_profile(body.get("pot_resistance_ohm"), body.get("fault_injected"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if "fault_injected" in body:
        storage.log_event("electrical", "warning" if p["fault_injected"] else "info",
                          "Virtual short-circuit fault INJECTED" if p["fault_injected"] else "Virtual fault cleared")
    broadcast("electrical", p)
    return api_electrical()


@app.get("/api/electrical/curve")
def api_curve():
    return electrical.theoretical_curve()


# ------------------------------------------------------------------ device / IoT
@app.get("/api/device")
def api_device():
    return {**pipeline.device_state, "mqtt_connected": link.connected, "broker": link.broker,
            "mqtt_messages": link.received, "topics": {k: C.topic(k) for k in ("telemetry", "edge", "status", "events", "config")},
            "replay_guard": pipeline.guard.snapshot(C.DEVICE_ID), "stats": pipeline.stats}


@app.post("/api/device/command")
def api_command(body: dict = Body(...)):
    action = body.get("action")
    allowed = {"load_on", "load_off", "auto_on", "auto_off", "buzz", "recalibrate", "set_threshold"}
    if action not in allowed:
        raise HTTPException(400, f"action must be one of {sorted(allowed)}")
    boot = pipeline.device_state.get("boot_id")
    if not boot:
        raise HTTPException(409, "no live device session yet - connect the ESP32 first")
    f = _state["cmd_seq_file"]
    seq = (json.loads(f.read_text())["seq"] if f.exists() else 0) + 1
    f.write_text(json.dumps({"seq": seq}))
    cmd = device_auth.sign_command({"device_id": C.DEVICE_ID, "boot_id": boot, "cmd_seq": seq, "action": action,
                                    "value": str(body.get("value", ""))}, C.DEVICE_SECRET)
    ok = link.publish(C.topic("config"), cmd)
    storage.log_event("command", "info" if ok else "warning",
                      f"Signed command '{action}' #{seq} {'published' if ok else 'NOT published (broker offline)'} to {C.topic('config')}")
    return {"published": ok, "command": cmd}


# ------------------------------------------------------------------ AI / ML / EDA
@app.get("/api/edge")
def api_edge(limit: int = 200):
    rows = [r for r in storage.read_rows() if r["transport"] != "historical_import"][-limit:]
    return {"threshold": pipeline.device_state.get("edge_threshold", C.EDGE_THRESHOLD),
            "series": [{"seq": int(r["seq"]), "edge_score": float(r["edge_score"] or 0), "edge_flag": r["edge_flag"] == "1",
                        "edge_ready": r["edge_ready"] == "1", "edge_feat": r["edge_feat"], "ml_flag": r["ml_flag"] == "1",
                        "ml_score": float(r["ml_score"]) if r["ml_score"] else None} for r in rows]}


@app.get("/api/ml/report")
def api_ml_report():
    p = C.ML_DIR / "ml_report.json"
    return {"status": predictor.status(), "report": json.loads(p.read_text()) if p.exists() else None}


@app.post("/api/ml/train")
async def api_ml_train():
    from .ml.train import train_all
    rep = await run_in_threadpool(train_all)
    broadcast("event", storage.log_event("ml", "success", "Models retrained (session-separated evaluation refreshed)"))
    return rep


@app.get("/api/eda/report")
def api_eda():
    p = C.EDA_DIR / "eda_report.json"
    return json.loads(p.read_text()) if p.exists() else {"status": "not_generated"}


@app.post("/api/eda/run")
async def api_eda_run():
    from .eda.run_eda import run
    res = await run_in_threadpool(run)
    broadcast("event", storage.log_event("eda", "success", f"EDA regenerated over {res.get('rows')} readings"))
    return res


# ------------------------------------------------------------------ blockchain / integrity
@app.get("/api/ledger")
def api_ledger():
    led = batcher.load_ledger()
    return {"chain": chain.status(), "ipfs_mode": ipfs.mode(), "batch_size": C.BATCH_SIZE,
            "pending_records": batcher.pending_count(), "batches": led["batches"][::-1]}


@app.get("/api/ledger/{batch_id}")
def api_batch(batch_id: int):
    led = batcher.load_ledger()
    b = next((x for x in led["batches"] if x["batch_id"] == batch_id), None)
    if not b:
        raise HTTPException(404, "batch not found")
    archive = json.loads((C.ARCHIVE / b["archive_file"]).read_text())
    return {"entry": b, "onchain": chain.get_batch(batch_id) if chain.online else None, "archive": archive}


@app.post("/api/ledger/seal")
def api_seal():
    e = batcher.seal(force=True)
    return {"sealed": e}


@app.post("/api/verify")
async def api_verify():
    rep = await run_in_threadpool(verify.verify_all)
    _state["last_verify"] = rep["summary"] | {"at": rep["verified_at"]}
    sev = "success" if rep["summary"]["verdict"] == "INTACT" else "critical"
    broadcast("event", storage.log_event("integrity", sev, f"Integrity verification: {rep['summary']['verdict']} "
                                         f"({rep['summary']['ok']}/{rep['summary']['batches']} batches OK, "
                                         f"{rep['summary']['tampered_records']} tampered records)"))
    return rep


@app.get("/api/verify/record/{record_id}")
def api_verify_record(record_id: str):
    return verify.prove_record(record_id)


@app.get("/api/demo/status")
def api_demo_status():
    return tamper_demo.status()


@app.post("/api/demo/tamper")
def api_demo_tamper(body: dict = Body(default={})):
    r = tamper_demo.tamper(body.get("mode", "edit"))
    broadcast("event", storage.recent_events(1)[0])
    return r


@app.post("/api/demo/restore")
def api_demo_restore():
    r = tamper_demo.restore()
    broadcast("event", storage.recent_events(1)[0])
    return r


# ------------------------------------------------------------------ security lab
@app.post("/api/security/run")
async def api_security_run():
    rep = await run_in_threadpool(lab.run_all)
    broadcast("security", rep)
    return rep


@app.get("/api/security/results")
def api_security_results():
    p = C.SECURITY_DIR / "security_tests.json"
    return json.loads(p.read_text()) if p.exists() else {"status": "not_run"}


# ------------------------------------------------------------------ ingestion fallback + websocket
@app.post("/api/ingest")
def api_ingest(body: dict = Body(...)):
    """USB-serial fallback when the MQTT broker is unreachable (same pipeline, same security checks)."""
    return pipeline.process_telemetry(body, "usb-serial-http")


@app.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await ws.accept()
    _clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "hello", "data": health_snapshot(light=True)}, default=str))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _clients.discard(ws)
