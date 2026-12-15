"""Import a raw Arduino-IDE serial capture (JSON lines printed by the ESP32) as a historical session.

    python -m tools.import_capture data/raw/session_02_arduino_capture.txt session_02_humidity_event

Historical captures were not HMAC-signed (that firmware had no security layer), so they are
stored with auth="not_applicable_historical" and transport="historical_import". Their
electrical values were simulated by the old firmware and are tagged firmware_sim_legacy.
Lines that are not complete JSON objects (boot ROM text, corrupted copy/paste) are skipped.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config as C  # noqa: E402
from backend import storage  # noqa: E402
from backend.ledger import batcher  # noqa: E402


def parse(path: Path) -> tuple[list[dict], int]:
    good, bad = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            if '"ts"' in line or '"temp"' in line:
                bad += 1
            continue
        try:
            d = json.loads(line)
            if not {"temp", "hum", "sound", "ts"} <= d.keys():
                raise ValueError
            good.append(d)
        except Exception:
            bad += 1
    return good, bad


def to_record(d: dict, session: str, seq: int) -> dict:
    return {
        "record_id": f"{session}-{seq:05d}", "session_id": session, "device_id": C.DEVICE_ID,
        "boot_id": session, "seq": seq, "ts_ms": int(d["ts"]), "received_at": None,
        "transport": "historical_import", "auth": "not_applicable_historical",
        "temp_C": d.get("temp"), "humidity_pct": d.get("hum"), "sound": d.get("sound"),
        "sound_avg": d.get("sound_avg"), "load_state": d.get("load_state", 0), "label": d.get("label", 0),
        "edge_ready": None, "edge_flag": None, "edge_score": None, "edge_feat": None, "fw": "hw_v8-legacy",
        "pot_resistance_ohm": None, "busV": d.get("busV"), "current_mA": d.get("current_mA"),
        "power_mW": d.get("power_mW"), "electrical_source": "firmware_sim_legacy", "fault_injected": 0,
    }


def import_capture(path: Path, session: str, anchor: bool = True) -> dict:
    existing = {r["session_id"] for r in storage.read_rows()}
    if session in existing:
        return {"session": session, "skipped": "already imported"}
    readings, bad = parse(path)
    for i, d in enumerate(readings, start=1):
        rec = to_record(d, session, i)
        storage.append_record(rec)
        if anchor:
            batcher.add_record(rec)
    if anchor:
        batcher.seal(force=True)  # close the session's final partial batch
    storage.log_event("import", "info", f"Imported {len(readings)} historical readings into {session} ({bad} malformed lines skipped)")
    return {"session": session, "imported": len(readings), "skipped_malformed": bad}


if __name__ == "__main__":
    print(import_capture(Path(sys.argv[1]), sys.argv[2]))
