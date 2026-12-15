"""Virtual potentiometer / software-emulated electrical subsystem.

The INA219 is not operational (failed I2C detection, solder damage), so current,
voltage and power are calculated by Python from the dashboard potentiometer:
    I_mA = V / (R_pot + R_series) * 1000        P_mW = V * I_mA
Every value carries electrical_source="backend_virtual" so it is never confused
with a physical measurement.
"""
from __future__ import annotations

import json
import threading

from . import config as C

_lock = threading.Lock()
_FILE = C.STATE / "electrical_profile.json"
_profile = {"pot_resistance_ohm": 6000.0, "fault_injected": 0}
if _FILE.exists():
    try:
        _profile.update(json.loads(_FILE.read_text()))
    except Exception:
        pass


def get_profile() -> dict:
    with _lock:
        return dict(_profile)


def set_profile(pot_resistance_ohm: float | None = None, fault_injected: int | None = None) -> dict:
    with _lock:
        if pot_resistance_ohm is not None:
            r = float(pot_resistance_ohm)
            if not (C.POT_MIN_OHM <= r <= C.POT_MAX_OHM):
                raise ValueError(f"resistance must be within {C.POT_MIN_OHM:.0f}-{C.POT_MAX_OHM:.0f} ohm")
            _profile["pot_resistance_ohm"] = round(r, 1)
        if fault_injected is not None:
            _profile["fault_injected"] = 1 if fault_injected else 0
        _FILE.write_text(json.dumps(_profile))
        return dict(_profile)


def compute(load_state: int, pot_ohm: float, fault: int = 0) -> dict:
    r_eff = C.FAULT_R_OHM if fault else pot_ohm
    if load_state:
        current = C.SUPPLY_V / (r_eff + C.SERIES_R_OHM) * 1000.0
    else:
        current = 0.0
    return {
        "pot_resistance_ohm": round(pot_ohm, 1),
        "busV": round(C.SUPPLY_V, 3),
        "current_mA": round(current, 4),
        "power_mW": round(C.SUPPLY_V * current, 4),
        "electrical_source": "backend_virtual",
        "fault_injected": int(bool(fault)),
    }


def reading_for(load_state: int) -> dict:
    p = get_profile()
    return compute(load_state, p["pot_resistance_ohm"], p["fault_injected"])


def theoretical_curve(points: int = 46) -> list[dict]:
    out = []
    for i in range(points):
        r = C.POT_MIN_OHM + (C.POT_MAX_OHM - C.POT_MIN_OHM) * i / (points - 1)
        e = compute(1, r)
        out.append({"r": round(r), "current_mA": e["current_mA"], "power_mW": e["power_mW"]})
    return out
