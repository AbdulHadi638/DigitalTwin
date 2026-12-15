"""Off-chain working storage: append-only CSV of normalized readings + JSONL event log.

readings.csv is the dataset EDA and ML read, and the file the integrity layer
protects. Columns in INTEGRITY_FIELDS are committed to the blockchain; the ML
columns are derived results that may legitimately be recomputed, so they are
kept out of the hash.
"""
from __future__ import annotations

import csv
import json
import threading
import time
from collections import deque
from datetime import datetime, timezone

from . import config as C

INTEGRITY_FIELDS: list[tuple[str, str]] = [
    ("record_id", "s"), ("session_id", "s"), ("device_id", "s"), ("boot_id", "s"),
    ("seq", "i"), ("ts_ms", "i"), ("received_at", "s"), ("transport", "s"), ("auth", "s"),
    ("temp_C", "f1"), ("humidity_pct", "f1"), ("sound", "i"), ("sound_avg", "i"),
    ("load_state", "i"), ("label", "i"),
    ("edge_ready", "i"), ("edge_flag", "i"), ("edge_score", "f3"), ("edge_feat", "s"),
    ("fw", "s"),
    ("pot_resistance_ohm", "f1"), ("busV", "f3"), ("current_mA", "f4"), ("power_mW", "f4"),
    ("electrical_source", "s"), ("fault_injected", "i"),
]
DERIVED_FIELDS = ["ml_score", "ml_flag", "elec_ml_score", "elec_ml_flag", "batch_id"]
COLUMNS = [f for f, _ in INTEGRITY_FIELDS] + DERIVED_FIELDS

_lock = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _norm(value, kind):
    if value is None or value == "" or (isinstance(value, float) and value != value):
        return None
    if kind == "s":
        return str(value)
    if kind == "i":
        return int(float(value))
    return round(float(value), int(kind[1]))


def canonical_record(row: dict) -> dict:
    """Typed, rounded, integrity-relevant view of a record (identical from live dict or CSV strings)."""
    return {f: _norm(row.get(f), k) for f, k in INTEGRITY_FIELDS}


def canonical_bytes(row: dict) -> bytes:
    return json.dumps(canonical_record(row), sort_keys=True, separators=(",", ":")).encode()


# ------------------------------------------------------------------ CSV
def ensure_csv() -> None:
    if not C.READINGS_CSV.exists():
        with open(C.READINGS_CSV, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(COLUMNS)


def append_record(rec: dict) -> None:
    ensure_csv()
    with _lock, open(C.READINGS_CSV, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writerow({k: ("" if rec.get(k) is None else rec.get(k)) for k in COLUMNS})


def read_rows(path=None) -> list[dict]:
    path = path or C.READINGS_CSV
    if not path.exists():
        return []
    with _lock, open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write_all(rows: list[dict], path=None) -> None:
    path = path or C.READINGS_CSV
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in COLUMNS})
    tmp.replace(path)


def rewrite_rows(rows: list[dict], path=None) -> None:
    with _lock:
        _write_all(rows, path)


def modify_rows(fn) -> None:
    """Atomically read-modify-write the CSV (no live append can slip in between)."""
    with _lock:
        with open(C.READINGS_CSV, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        _write_all(fn(rows))


def update_derived(updates: dict[str, dict]) -> None:
    """Atomically set DERIVED (non-integrity) columns for the given record ids."""
    with _lock:
        if not C.READINGS_CSV.exists():
            return
        with open(C.READINGS_CSV, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        for r in rows:
            u = updates.get(r["record_id"])
            if u:
                for k, v in u.items():
                    if k in DERIVED_FIELDS:
                        r[k] = v
        _write_all(rows)


# ------------------------------------------------------------------ events
_recent_events: deque = deque(maxlen=300)


def log_event(kind: str, severity: str, message: str, **extra) -> dict:
    ev = {"time": now_iso(), "epoch": time.time(), "kind": kind, "severity": severity,
          "message": message, **extra}
    _recent_events.append(ev)
    with _lock, open(C.EVENTS_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev) + "\n")
    return ev


def recent_events(limit: int = 100) -> list[dict]:
    if not _recent_events and C.EVENTS_LOG.exists():
        lines = C.EVENTS_LOG.read_text(encoding="utf-8").splitlines()[-300:]
        for ln in lines:
            try:
                _recent_events.append(json.loads(ln))
            except Exception:
                pass
    return list(_recent_events)[-limit:][::-1]
