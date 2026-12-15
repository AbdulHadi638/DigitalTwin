"""Feature engineering shared by EDA, training and live inference."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import storage

BASELINE_N = 15  # first N readings of a session define its temperature baseline

ENV_FEATURES = ["temp_rel", "humidity_pct", "d_temp", "d_hum", "hum_std5",
                "log_sound", "log_sound_max5", "load_state"]
ELEC_FEATURES = ["pot_resistance_ohm", "current_mA", "busV", "power_mW", "load_state", "ohm_residual"]

NUMERIC = ["seq", "ts_ms", "temp_C", "humidity_pct", "sound", "sound_avg", "load_state", "label",
           "edge_ready", "edge_flag", "edge_score", "pot_resistance_ohm", "busV", "current_mA", "power_mW",
           "fault_injected", "ml_score", "ml_flag", "elec_ml_score", "elec_ml_flag", "batch_id"]


def dew_point(t, rh):
    a, b = 17.62, 243.12
    rh = np.clip(rh, 1e-3, 100)
    g = np.log(rh / 100.0) + a * t / (b + t)
    return b * g / (a - g)


def abs_humidity(t, rh):
    """g/m^3"""
    return 6.112 * np.exp(17.67 * t / (t + 243.5)) * rh * 2.1674 / (273.15 + t)


def load_df(path=None) -> pd.DataFrame:
    rows = storage.read_rows(path)
    df = pd.DataFrame(rows, columns=storage.COLUMNS)
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["received_at"] = pd.to_datetime(df["received_at"], errors="coerce", utc=True)
    return df


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df = df.sort_values(["session_id", "ts_ms"], kind="stable")
    g = df.groupby("session_id", sort=False)
    base = g["temp_C"].transform(lambda s: s.head(BASELINE_N).median())
    df["temp_rel"] = df["temp_C"] - base
    df["d_temp"] = g["temp_C"].diff().fillna(0.0)
    df["d_hum"] = g["humidity_pct"].diff().fillna(0.0)
    df["hum_std5"] = g["humidity_pct"].transform(lambda s: s.rolling(5, min_periods=1).std()).fillna(0.0)
    df["log_sound"] = np.log1p(df["sound"].clip(lower=0))
    df["log_sound_avg"] = np.log1p(df["sound_avg"].clip(lower=0))
    df["log_sound_max5"] = g["log_sound"].transform(lambda s: s.rolling(5, min_periods=1).max())
    df["dew_point_C"] = dew_point(df["temp_C"], df["humidity_pct"])
    df["abs_hum_gm3"] = abs_humidity(df["temp_C"], df["humidity_pct"])
    df["t_s"] = g["ts_ms"].transform(lambda s: (s - s.min()) / 1000.0)
    expected = np.where(df["load_state"] == 1, df["busV"] / (df["pot_resistance_ohm"] + 220.0) * 1000.0, 0.0)
    df["ohm_residual"] = df["current_mA"] - expected
    return df.sort_index()


def reference_events(df: pd.DataFrame) -> pd.Series:
    """Transparent RULE-DERIVED reference labels (not manual ground truth):
    humidity saturation (RH >= 95 %, condensation/breath on the DHT22), a temperature excursion of
    >= 2 C from the session baseline, or a loud acoustic burst (peak-to-peak >= 3000 ADC counts)."""
    return ((df["humidity_pct"] >= 95) | (df["temp_rel"].abs() >= 2.0) | (df["sound"] >= 3000)).astype(int)


class OnlineContext:
    """Keeps the last few readings per session so live inference gets the same features as training."""

    def __init__(self):
        self.buf: dict[str, list[dict]] = {}
        self.first: dict[str, list[float]] = {}

    def features(self, rec: dict) -> pd.DataFrame:
        first = self.first.setdefault(rec["session_id"], [])
        if len(first) < BASELINE_N and rec.get("temp_C") is not None:
            first.append(float(rec["temp_C"]))
        b = self.buf.setdefault(rec["session_id"], [])
        b.append(rec)
        if len(b) > 40:
            del b[: len(b) - 40]
        df = pd.DataFrame(b)
        for c in NUMERIC:
            if c in df:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        df = add_features(df)
        last = df.iloc[[-1]].copy()
        if first:
            last["temp_rel"] = last["temp_C"] - float(np.median(first))
        return last
