"""First-run setup: import the real Arduino captures, seal/anchor them, train ML, run EDA.

    python -m backend.bootstrap            (idempotent; --reset wipes generated data first)
"""
from __future__ import annotations

import json
import shutil
import sys

from . import config as C


def reset():
    for p in [C.READINGS_CSV, C.EVENTS_LOG, C.LEDGER_JSON, C.DATA / "analytics.db"]:
        p.unlink(missing_ok=True)
    for d in [C.STATE, C.ARCHIVE, C.IPFS_LOCAL, C.MODELS, C.EDA_DIR, C.ML_DIR, C.SECURITY_DIR]:
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)


def run(retrain: bool = True) -> dict:
    from pathlib import Path
    from tools.import_capture import import_capture
    from .ml.train import train_all
    from .eda.run_eda import run as run_eda

    out = {"imports": []}
    meta = json.loads((C.DATA / "sessions.json").read_text())
    for sid, m in sorted(meta.items(), key=lambda kv: kv[1].get("order", 99)):
        if m.get("source", "").startswith("data/raw/"):
            out["imports"].append(import_capture(C.ROOT / m["source"], sid))
    if retrain or not (C.MODELS / "env_iforest.joblib").exists():
        rep = train_all()
        out["ml"] = rep.get("environment", {}).get("status")
        out["eda"] = run_eda().get("rows")
    return out


if __name__ == "__main__":
    sys.path.insert(0, str(C.ROOT))
    if "--reset" in sys.argv:
        reset()
    print(json.dumps(run(), indent=2))
