"""Live tamper demo on the REAL dataset (reversible). Talks to the running backend.

    python -m tools.tamper                 change the humidity of one anchored historical record
    python -m tools.tamper --delete        delete one anchored record instead
    python -m tools.tamper --restore       put the original record back
Then press "Verify dataset integrity" in the dashboard. (Same as the buttons on the Verification page.)
"""
from __future__ import annotations

import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import config as C  # noqa: E402

BASE = f"http://{C.API_HOST}:{C.API_PORT}/api/demo"

if __name__ == "__main__":
    try:
        if "--restore" in sys.argv:
            r = requests.post(f"{BASE}/restore", timeout=10)
        else:
            r = requests.post(f"{BASE}/tamper", json={"mode": "delete" if "--delete" in sys.argv else "edit"}, timeout=10)
        print(r.json()["message"])
    except requests.ConnectionError:
        print("backend is not running - start it with: python launch.py")
