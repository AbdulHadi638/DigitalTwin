"""Reversible tamper demo on the REAL dataset (runs inside the backend so it shares the CSV lock)."""
from __future__ import annotations

import json

from .. import config as C
from .. import storage
from ..ledger.batcher import load_ledger

BACKUP = C.STATE / "tamper_backup.json"


def status() -> dict:
    return {"active": BACKUP.exists(), **(json.loads(BACKUP.read_text()) if BACKUP.exists() else {})}


def tamper(mode: str = "edit") -> dict:
    if BACKUP.exists():
        return {"ok": False, "message": "a tamper is already active - restore it first"}
    led = load_ledger()
    if not led["batches"]:
        return {"ok": False, "message": "no sealed batches yet"}
    target = led["batches"][min(4, len(led["batches"]) - 1)]["record_ids"][2]
    msg = {}

    def fn(rows):
        idx = next(i for i, r in enumerate(rows) if r["record_id"] == target)
        BACKUP.write_text(json.dumps({"index": idx, "mode": mode, "row": dict(rows[idx])}))
        if mode == "delete":
            msg["message"] = f"deleted record {target}"
            return rows[:idx] + rows[idx + 1:]
        old = rows[idx]["humidity_pct"]
        rows[idx]["humidity_pct"] = str(round(float(old) - 9.9, 1))
        msg["message"] = f"record {target}: humidity_pct {old} -> {rows[idx]['humidity_pct']}"
        return rows
    storage.modify_rows(fn)
    storage.log_event("integrity", "warning", f"TAMPER DEMO: {msg['message']} (press Verify)")
    return {"ok": True, **msg}


def restore() -> dict:
    if not BACKUP.exists():
        return {"ok": False, "message": "nothing to restore"}
    b = json.loads(BACKUP.read_text())

    def fn(rows):
        out = [r for r in rows if r["record_id"] != b["row"]["record_id"]]
        out.insert(min(b["index"], len(out)), b["row"])
        return out
    storage.modify_rows(fn)
    BACKUP.unlink()
    storage.log_event("integrity", "info", f"TAMPER DEMO: record {b['row']['record_id']} restored")
    return {"ok": True, "message": f"record {b['row']['record_id']} restored"}
