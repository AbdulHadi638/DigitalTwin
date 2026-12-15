"""HMAC-SHA256 device authentication.

The ESP32 signs a canonical pipe-joined string of its telemetry fields with a
device-specific secret. Floats are formatted with a fixed number of decimals
both in C (snprintf) and here, so both sides produce byte-identical strings.
Keep CANONICAL_FIELDS in sync with buildCanonical() in firmware/secure_link.h.
"""
from __future__ import annotations

import hashlib
import hmac
import math
from typing import Any

PROTOCOL = "v1"

# (field, format) ; format: "s" string, "d" int, ".Nf" float with N decimals (None/NaN -> "nan")
CANONICAL_FIELDS: list[tuple[str, str]] = [
    ("device_id", "s"),
    ("boot_id", "s"),
    ("seq", "d"),
    ("ts_ms", "d"),
    ("temp_C", ".1f"),
    ("humidity_pct", ".1f"),
    ("sound", "d"),
    ("sound_avg", "d"),
    ("load_state", "d"),
    ("label", "d"),
    ("edge_ready", "d"),
    ("edge_flag", "d"),
    ("edge_score", ".3f"),
    ("edge_feat", "s"),
    ("ina_current_mA", ".2f"),
    ("fw", "s"),
]


def _fmt(value: Any, fmt: str) -> str:
    if fmt == "s":
        return "" if value is None else str(value)
    if fmt == "d":
        return str(int(value))
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "nan"
    return format(float(value), fmt)


def canonical_string(msg: dict) -> str:
    return PROTOCOL + "|" + "|".join(_fmt(msg.get(f), fmt) for f, fmt in CANONICAL_FIELDS)


def sign(msg: dict, secret: str) -> str:
    return hmac.new(secret.encode(), canonical_string(msg).encode(), hashlib.sha256).hexdigest()


def verify(msg: dict, secret: str) -> bool:
    mac = str(msg.get("mac", ""))
    if len(mac) != 64:
        return False
    return hmac.compare_digest(mac.lower(), sign(msg, secret))


# ---- signed downlink commands (laptop -> ESP32)
def command_string(cmd: dict) -> str:
    return f"cmd1|{cmd['device_id']}|{cmd['boot_id']}|{int(cmd['cmd_seq'])}|{cmd['action']}|{cmd.get('value', '')}"


def sign_command(cmd: dict, secret: str) -> dict:
    out = dict(cmd)
    out["mac"] = hmac.new(secret.encode(), command_string(cmd).encode(), hashlib.sha256).hexdigest()
    return out
