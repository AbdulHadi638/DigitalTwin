"""Laptop-side machine learning: Isolation Forest (primary) + comparison detectors.

Two separate experimental tracks (never mixed):
  * ENVIRONMENT model - real ESP32 channels (temperature, humidity, sound, load state)
  * ELECTRICAL model  - software-emulated virtual-potentiometer channels (backend_virtual rows only)

Evaluation is session-separated: models are fitted on baseline session(s) and
scored on other sessions. Ground truth = manual push-button labels when a test
session contains any; otherwise transparent rule-derived reference events
(see features.reference_events) - reported as such, never as manual accuracy.
"""
from __future__ import annotations

import json
import os
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (cohen_kappa_score, confusion_matrix, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler, StandardScaler

from .. import config as C
from .. import storage
from . import edge_port
from .features import ELEC_FEATURES, ENV_FEATURES, add_features, load_df, reference_events

warnings.filterwarnings("ignore")
SESSIONS_FILE = C.DATA / "sessions.json"
MIN_ELEC_ROWS = 30
RZ_THRESHOLD = 4.0


def session_meta() -> dict:
    return json.loads(SESSIONS_FILE.read_text()) if SESSIONS_FILE.exists() else {}


def baseline_sessions(df: pd.DataFrame) -> list[str]:
    meta = session_meta()
    base = [s for s, m in meta.items() if m.get("role") == "baseline" and s in set(df["session_id"])]
    if not base:  # fall back to the earliest session
        base = [df.sort_values("received_at")["session_id"].iloc[0]]
    return base


def _metrics(y, pred, score=None) -> dict:
    out = {
        "n": int(len(y)), "positives": int(y.sum()), "flagged": int(pred.sum()),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 3),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 3),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 3),
        "confusion": confusion_matrix(y, pred, labels=[0, 1]).tolist(),
    }
    if score is not None and 0 < y.sum() < len(y):
        out["roc_auc"] = round(float(roc_auc_score(y, score)), 3)
    return out


def _explain(row: pd.Series, med: pd.Series, mad: pd.Series) -> str:
    z = ((row[ENV_FEATURES] - med) / mad).abs()
    f = z.idxmax()
    return f"{f} {z[f]:.1f} robust-sigma"


def train_environment(df: pd.DataFrame) -> dict:
    base = baseline_sessions(df)
    train = df[df["session_id"].isin(base) & (df["label"] == 0)].dropna(subset=ENV_FEATURES)
    test = df[~df["session_id"].isin(base)].dropna(subset=ENV_FEATURES)
    if len(train) < 20:
        return {"status": "insufficient_data", "train_rows": int(len(train))}

    Xtr = train[ENV_FEATURES].values
    iso = make_pipeline(StandardScaler(), IsolationForest(n_estimators=300, contamination=0.03, random_state=42))
    iso.fit(Xtr)
    lof = make_pipeline(StandardScaler(), LocalOutlierFactor(n_neighbors=15, novelty=True, contamination=0.03))
    lof.fit(Xtr)
    med = train[ENV_FEATURES].median()
    mad = (train[ENV_FEATURES] - med).abs().median().replace(0, np.nan).fillna(
        train[ENV_FEATURES].std().replace(0, 1.0)) * 1.4826
    mad = mad.clip(lower=1e-3)

    joblib.dump({"model": iso, "lof": lof, "features": ENV_FEATURES, "median": med, "mad": mad,
                 "rz_threshold": RZ_THRESHOLD, "trained_on": base, "rows": int(len(train))},
                C.MODELS / "env_iforest.joblib.tmp")
    os.replace(C.MODELS / "env_iforest.joblib.tmp", C.MODELS / "env_iforest.joblib")

    # ---- score everything (for the dashboard + EDA anomaly distributions)
    all_ok = df.dropna(subset=ENV_FEATURES)
    Xall = all_ok[ENV_FEATURES].values
    scores = pd.Series(-iso.decision_function(Xall), index=all_ok.index)
    votes = ((scores.values > 0).astype(int) + (-lof.decision_function(Xall) > 0).astype(int)
             + (((all_ok[ENV_FEATURES] - med) / mad).abs().max(axis=1).values > RZ_THRESHOLD).astype(int))
    ens_flag = pd.Series((votes >= 2).astype(int), index=all_ok.index)
    report = {"status": "trained", "baseline_sessions": base, "train_rows": int(len(train)),
              "features": ENV_FEATURES, "algorithm": "IsolationForest(n_estimators=300, contamination=0.03)"}

    if len(test):
        man = test["label"].astype(int)
        has_manual = man.sum() > 0
        y = man if has_manual else reference_events(test)
        Xte = test[ENV_FEATURES].values
        s_iso = -iso.decision_function(Xte)
        s_lof = -lof.decision_function(Xte)
        rz = ((test[ENV_FEATURES] - med) / mad).abs().max(axis=1).values
        edge = edge_port.replay(test)
        edge_flag = np.array([e[1] for e in edge])
        edge_ready = np.array([e[0] for e in edge])
        preds = {
            "IsolationForest": ((s_iso > 0).astype(int), s_iso),
            "LocalOutlierFactor": ((s_lof > 0).astype(int), s_lof),
            "RobustZ (MAD > 4)": ((rz > RZ_THRESHOLD).astype(int), rz),
        }
        vote = sum(p for p, _ in preds.values())
        preds["Ensemble (2-of-3 vote)"] = ((vote >= 2).astype(int), (s_iso > 0) + (s_lof > 0) + (rz > RZ_THRESHOLD) + s_iso)
        preds["EdgeAI z-score (ESP32 replica)"] = (edge_flag, np.array([e[2] for e in edge]))
        comp = {k: _metrics(y.values, p, s) for k, (p, s) in preds.items()}
        names = list(preds)
        kappa = {f"{a} vs {b}": round(float(cohen_kappa_score(preds[a][0], preds[b][0])), 3)
                 for i, a in enumerate(names) for b in names[i + 1:]}
        test_sessions = sorted(test["session_id"].unique())
        report.update({
            "note": ("Isolation Forest cannot extrapolate: split values are drawn inside the training range, so a reading far "
                     "outside it (e.g. RH = 100 %) is isolated no faster than the most extreme training point. Distance/"
                     "deviation-based detectors (LOF, robust z) catch these regimes, hence the live 2-of-3 ensemble."),
            "test_sessions": test_sessions, "test_rows": int(len(test)),
            "ground_truth": "manual push-button labels" if has_manual else
            "rule-derived reference events (RH>=95% | |temp-baseline|>=2C | sound>=3000) - NOT manual labels",
            "comparison": comp, "agreement_kappa": kappa,
            "edge_ready_fraction": round(float(edge_ready.mean()), 3),
        })
        # per-session flag rates
        tmp = test.assign(iso=(s_iso > 0).astype(int), edge=edge_flag, ref=y.values)
        report["per_session"] = tmp.groupby("session_id")[["iso", "edge", "ref"]].mean().round(3).reset_index().to_dict("records")
    else:
        report.update({"test_sessions": [], "note": "only one session available - no held-out evaluation"})

    top = all_ok.assign(score=scores).sort_values("score", ascending=False).head(12)
    report["top_anomalies"] = [{"record_id": r["record_id"], "session_id": r["session_id"], "seq": int(r["seq"]),
                                "score": round(float(r["score"]), 3), "why": _explain(r, med, mad),
                                "temp_C": float(r["temp_C"]), "humidity_pct": float(r["humidity_pct"]),
                                "sound": int(r["sound"])} for _, r in top.iterrows()]
    return report, (scores, ens_flag)


def train_electrical(df: pd.DataFrame) -> dict:
    ev = df[(df["electrical_source"] == "backend_virtual")].dropna(subset=ELEC_FEATURES)
    clean = ev[ev["fault_injected"] == 0]
    if len(clean) < MIN_ELEC_ROWS:
        return {"status": "waiting_for_data", "rows": int(len(clean)), "required": MIN_ELEC_ROWS,
                "note": "collect live readings with the virtual potentiometer to train this model"}
    iso = make_pipeline(RobustScaler(), IsolationForest(n_estimators=200, contamination=0.02, random_state=7))
    iso.fit(clean[ELEC_FEATURES].values)
    joblib.dump({"model": iso, "features": ELEC_FEATURES, "rows": int(len(clean))}, C.MODELS / "elec_iforest.joblib.tmp")
    os.replace(C.MODELS / "elec_iforest.joblib.tmp", C.MODELS / "elec_iforest.joblib")
    rep = {"status": "trained", "rows": int(len(clean)), "features": ELEC_FEATURES,
           "algorithm": "IsolationForest(n_estimators=200, contamination=0.02)",
           "source": "backend_virtual (software-emulated, INA219 not operational)"}
    faults = ev[ev["fault_injected"] == 1]
    if len(faults):
        y = ev["fault_injected"].astype(int).values
        s = -iso.decision_function(ev[ELEC_FEATURES].values)
        rep["fault_injection_test"] = _metrics(y, (s > 0).astype(int), s)
    return rep


def train_all() -> dict:
    df = add_features(load_df())
    if df.empty:
        return {"status": "no_data"}
    env = train_environment(df)
    env_report, scored = env if isinstance(env, tuple) else (env, None)
    report = {"generated_at": storage.now_iso(), "rows": int(len(df)),
              "sessions": sorted(df["session_id"].unique().tolist()),
              "environment": env_report, "electrical": train_electrical(df)}
    if scored is not None:
        # write derived ML columns back to the CSV (they are excluded from the integrity hash)
        scores, ens = scored
        ids = df.loc[scores.index, "record_id"].values
        storage.update_derived({rid: {"ml_score": round(float(sc), 4), "ml_flag": int(fl)}
                                for rid, sc, fl in zip(ids, scores.values, ens.values)})
    (C.ML_DIR / "ml_report.json").write_text(json.dumps(report, indent=2, default=str))
    try:
        from . import figures
        figures.make_all(report)
    except Exception as exc:  # figures are optional
        report["figures_error"] = str(exc)
    return report


if __name__ == "__main__":
    print(json.dumps(train_all(), indent=2, default=str)[:4000])
