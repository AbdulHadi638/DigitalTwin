"""Replay and freshness protection.

The ESP32 has no real-time clock, so freshness is checked relative to its uptime:
  * boot_id   - random per power-up, covered by the HMAC
  * seq       - strictly increasing within a boot
  * ts_ms     - device uptime, strictly increasing within a boot
  * arrival   - must match the boot's clock anchor (first arrival - ts_ms) within a tolerance,
                so a captured packet held back and re-sent later is stale.
Packets from an older, already-superseded boot session are rejected outright.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path


class ReplayGuard:
    def __init__(self, state_file: Path | None, tolerance_s: float = 30.0):
        self.state_file = state_file
        self.tolerance_s = tolerance_s
        self.lock = threading.Lock()
        self.state: dict[str, dict] = {}
        if state_file and state_file.exists():
            try:
                self.state = json.loads(state_file.read_text())
            except Exception:
                self.state = {}

    def _save(self) -> None:
        if self.state_file:
            self.state_file.write_text(json.dumps(self.state, indent=1))

    def check(self, device_id: str, boot_id: str, seq: int, ts_ms: int, now: float | None = None,
              commit: bool = True) -> tuple[bool, str]:
        now = time.time() if now is None else now
        with self.lock:
            d = self.state.setdefault(device_id, {"boot_id": None, "last_seq": -1, "last_ts": -1,
                                                  "anchor": None, "old_boots": []})
            if boot_id in d["old_boots"]:
                return False, f"stale boot session {boot_id} (device has rebooted since)"
            if boot_id != d["boot_id"]:
                # first packet of a new boot session (boot_id is HMAC-protected, cannot be forged)
                if not commit:
                    return True, "new boot session"
                if d["boot_id"]:
                    d["old_boots"] = (d["old_boots"] + [d["boot_id"]])[-200:]
                d.update(boot_id=boot_id, last_seq=seq, last_ts=ts_ms, anchor=now - ts_ms / 1000.0)
                self._save()
                return True, "new boot session"
            if seq <= d["last_seq"]:
                return False, f"replayed/duplicate sequence {seq} (last accepted {d['last_seq']})"
            if ts_ms <= d["last_ts"]:
                return False, f"non-monotonic device timestamp {ts_ms} ms"
            expected = d["anchor"] + ts_ms / 1000.0
            drift = now - expected
            if drift > self.tolerance_s:
                return False, f"stale message: arrived {drift:.1f}s later than its device timestamp allows"
            if commit:
                if drift < 0:  # arrived 'early' -> earlier anchor estimate included latency
                    d["anchor"] = now - ts_ms / 1000.0
                d["last_seq"], d["last_ts"] = seq, ts_ms
                self._save()
            return True, "fresh"

    def snapshot(self, device_id: str) -> dict:
        with self.lock:
            return dict(self.state.get(device_id, {}))
