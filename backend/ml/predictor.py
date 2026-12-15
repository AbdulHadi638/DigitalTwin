"""Live inference for every accepted reading (runs inside the FastAPI ingestion pipeline)."""
from __future__ import annotations

import threading

import joblib
import numpy as np

from .. import config as C
from .features import ELEC_FEATURES, ENV_FEATURES, OnlineContext

_lock = threading.Lock()
_ctx = OnlineContext()
_models = {"env": None, "elec": None, "mtime": {}}


def _load(name: str):
    p = C.MODELS / f"{name}_iforest.joblib"
    if not p.exists():
        _models[name] = None
        return None
    mt = p.stat().st_mtime
    if _models["mtime"].get(name) != mt:
        try:
            _models[name] = joblib.load(p)
            _models["mtime"][name] = mt
        except Exception:
            pass  # file is being rewritten by a training run - keep the previous model
    return _models[name]


def status() -> dict:
    env, elec = _load("env"), _load("elec")
    return {"environment_model": bool(env), "electrical_model": bool(elec),
            "env_trained_on": env["trained_on"] if env else None, "env_rows": env["rows"] if env else 0,
            "elec_rows": elec["rows"] if elec else 0}


def score(rec: dict) -> dict:
    out = {"ml_score": None, "ml_flag": None, "ml_why": None, "elec_ml_score": None, "elec_ml_flag": None}
    with _lock:
        feats = _ctx.features(rec)
        env = _load("env")
        if env is not None and not feats[ENV_FEATURES].isna().any(axis=None):
            X = feats[ENV_FEATURES].values
            s = float(-env["model"].decision_function(X)[0])
            s_lof = float(-env["lof"].decision_function(X)[0])
            z = ((feats[ENV_FEATURES].iloc[0] - env["median"]) / env["mad"]).abs()
            votes = int(s > 0) + int(s_lof > 0) + int(z.max() > env["rz_threshold"])
            out.update(ml_score=round(s, 4), ml_flag=int(votes >= 2), ml_votes=votes,
                       ml_iforest_flag=int(s > 0), ml_lof_score=round(s_lof, 4), ml_rz=round(float(z.max()), 2))
            f = z.idxmax()
            out["ml_why"] = f"{f} ({z[f]:.1f} robust-sigma)"
        elec = _load("elec")
        if elec is not None and not feats[ELEC_FEATURES].isna().any(axis=None):
            s = float(-elec["model"].decision_function(feats[ELEC_FEATURES].values)[0])
            out["elec_ml_score"], out["elec_ml_flag"] = round(s, 4), int(s > 0)
    return out
