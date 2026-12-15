"""Exploratory Data Analysis: SQL analytics + statistics + figures + auto-generated insights.

Run:  python -m backend.eda.run_eda
Outputs: reports/eda/*.png, eda_report.json, eda_report.md, data/analytics.db (SQLite)
Real ESP32 channels and software-emulated electrical channels are analysed separately.
"""
from __future__ import annotations

import json
import re
import sqlite3

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

from .. import config as C
from .. import electrical
from .. import plotstyle as P
from .. import storage
from ..ledger.batcher import load_ledger
from ..ml.features import add_features, load_df, reference_events

DB = C.DATA / "analytics.db"
SENSORS = {"temp_C": "Temperature [°C]", "humidity_pct": "Relative humidity [%]", "sound": "Sound peak-to-peak [ADC]"}


# ------------------------------------------------------------------ SQL layer
def build_db(df: pd.DataFrame) -> sqlite3.Connection:
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    order = {s: i for i, s in enumerate(_session_order(df))}
    d = df.drop(columns=["received_at"]).assign(received_order=df["session_id"].map(order))
    d.to_sql("readings", con, index=False)
    led = load_ledger()
    pd.DataFrame([{k: b.get(k) for k in ("batch_id", "record_count", "merkle_root", "batch_hash", "cid",
                                         "anchored", "tx_hash", "block")} for b in led["batches"]]
                 or [{"batch_id": None, "anchored": None}]).to_sql("batches", con, index=False)
    pd.DataFrame([{"batch_id": b["batch_id"], "record_id": r} for b in led["batches"] for r in b["record_ids"]]
                 or [{"batch_id": None, "record_id": None}]).to_sql("batch_records", con, index=False)
    con.commit()
    return con


def run_queries(con) -> list[dict]:
    text = (C.ROOT / "backend" / "eda" / "queries.sql").read_text(encoding="utf-8")
    out = []
    for block in re.split(r"\n(?=-- name:)", text):
        m = re.search(r"-- name:\s*(\S+)\s*\n-- title:\s*(.+?)\n(.*)", block, re.S)
        if not m:
            continue
        name, title, sql = m.group(1), m.group(2).strip(), m.group(3).strip().rstrip(";")
        try:
            res = pd.read_sql_query(sql, con)
            out.append({"name": name, "title": title, "sql": sql, "columns": list(res.columns),
                        "rows": json.loads(res.to_json(orient="values"))})
        except Exception as exc:
            out.append({"name": name, "title": title, "sql": sql, "error": str(exc), "columns": [], "rows": []})
    return out


def _session_order(df):
    meta = json.loads((C.DATA / "sessions.json").read_text()) if (C.DATA / "sessions.json").exists() else {}
    sessions = list(dict.fromkeys(df["session_id"]))
    return sorted(sessions, key=lambda s: (meta.get(s, {}).get("order", 999), s))


# ------------------------------------------------------------------ statistics
def describe(df) -> list[dict]:
    rows = []
    for c, lab in {**SENSORS, "sound_avg": "Sound mean [ADC]"}.items():
        s = df[c].dropna()
        rows.append({"variable": lab, "n": int(s.size), "mean": round(s.mean(), 3), "median": round(s.median(), 3),
                     "std": round(s.std(), 3), "min": round(s.min(), 3), "max": round(s.max(), 3),
                     "iqr": round(s.quantile(.75) - s.quantile(.25), 3), "skew": round(float(stats.skew(s)), 3),
                     "kurtosis": round(float(stats.kurtosis(s)), 3)})
    return rows


def load_tests(df) -> list[dict]:
    out = []
    on, off = df[df["load_state"] == 1], df[df["load_state"] == 0]
    for c, lab in SENSORS.items():
        a, b = on[c].dropna(), off[c].dropna()
        if len(a) < 5 or len(b) < 5:
            continue
        u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        r_rb = 1 - 2 * u / (len(a) * len(b))
        out.append({"variable": lab, "median_on": round(a.median(), 2), "median_off": round(b.median(), 2),
                    "U": round(float(u), 1), "p_value": float(f"{p:.4g}"), "rank_biserial": round(float(r_rb), 3),
                    "significant_5pct": bool(p < 0.05)})
    return out


def change_points(series: np.ndarray, max_cp: int = 4, min_size: int = 6) -> list[int]:
    """Binary segmentation on the mean (least-squares cost)."""
    def best_split(x):
        n = len(x)
        if n < 2 * min_size:
            return None, 0
        cs, cs2 = np.cumsum(x), np.cumsum(x * x)
        total = cs2[-1] - cs[-1] ** 2 / n
        best, gain = None, 0
        for k in range(min_size, n - min_size):
            left = cs2[k - 1] - cs[k - 1] ** 2 / k
            right = (cs2[-1] - cs2[k - 1]) - (cs[-1] - cs[k - 1]) ** 2 / (n - k)
            g = total - left - right
            if g > gain:
                best, gain = k, g
        return best, gain

    segs, cps = [(0, len(series))], []
    thresh = np.var(series) * len(series) * 0.08
    for _ in range(max_cp):
        cand = []
        for a, b in segs:
            k, g = best_split(series[a:b])
            if k is not None and g > thresh:
                cand.append((g, a, b, a + k))
        if not cand:
            break
        g, a, b, k = max(cand)
        segs.remove((a, b)); segs += [(a, k), (k, b)]; cps.append(k)
    return sorted(cps)


def cross_corr(x, y, max_lag=15):
    x, y = (x - x.mean()) / (x.std() or 1), (y - y.mean()) / (y.std() or 1)
    lags = range(-max_lag, max_lag + 1)
    vals = [float(np.mean(x[max(0, -l):len(x) - max(0, l)] * y[max(0, l):len(y) - max(0, -l)])) for l in lags]
    return list(lags), vals


# ------------------------------------------------------------------ figures
def _shade_load(ax, g):
    t, ls = g["t_s"].values, g["load_state"].values
    for i in range(len(t)):
        if ls[i] == 1:
            ax.axvspan(t[i] - 1.0, t[i] + 1.0, color=P.GREEN, alpha=0.07, lw=0)


def figures(df, sessions, cps) -> list[dict]:
    P.apply()
    figs = []

    def add(name, title, caption):
        figs.append({"file": name, "title": title, "caption": caption})

    # 1 time series
    fig, axes = plt.subplots(3, len(sessions), figsize=(5.6 * len(sessions), 7.2), squeeze=False, sharey="row")
    for j, s in enumerate(sessions):
        g = df[df["session_id"] == s]
        for i, (c, lab) in enumerate(SENSORS.items()):
            ax = axes[i, j]
            _shade_load(ax, g)
            ax.plot(g["t_s"], g[c], color=[P.AMBER, P.BLUE, P.GREEN][i], lw=1.3)
            if c == "humidity_pct":
                for k in cps.get(s, []):
                    ax.axvline(g["t_s"].iloc[k], color=P.RED, ls="--", lw=1)
            if i == 0:
                ax.set_title(s)
            if j == 0:
                ax.set_ylabel(lab)
        axes[-1, j].set_xlabel("time in session [s]  (green band = load ON)")
    P.save(fig, C.EDA_DIR / "01_timeseries.png")
    add("01_timeseries.png", "Sensor time series", "Real ESP32 channels per session. Green bands = MOSFET load ON; red dashed = detected humidity change-points.")

    # 2 distributions
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4))
    for ax, (c, lab) in zip(axes, SENSORS.items()):
        for s, col in zip(sessions, P.PALETTE):
            d = df.loc[df["session_id"] == s, c].dropna()
            if c == "sound":
                d = np.log1p(d)
            sns.histplot(d, ax=ax, color=col, alpha=0.45, kde=True, stat="density", label=s, bins=25)
        ax.set_xlabel(("log1p " if c == "sound" else "") + lab)
        ax.legend(fontsize=7)
    P.save(fig, C.EDA_DIR / "02_distributions.png")
    add("02_distributions.png", "Distributions by session", "Histograms + KDE. Sound is shown on a log1p scale because it is dominated by silence with rare bursts.")

    # 3 correlation
    cols = ["temp_C", "humidity_pct", "sound", "sound_avg", "load_state", "dew_point_C", "abs_hum_gm3", "d_temp", "d_hum"]
    corr = df[cols].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(7.2, 6))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap=sns.diverging_palette(145, 250, s=70, l=45, as_cmap=True),
                vmin=-1, vmax=1, ax=ax, cbar_kws={"shrink": .7}, annot_kws={"size": 7})
    ax.set_title("Spearman rank correlation")
    P.save(fig, C.EDA_DIR / "03_correlation.png")
    add("03_correlation.png", "Correlation heatmap", "Spearman (rank) correlations - robust to the heavy-tailed sound channel.")

    # 4 load-state comparison
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
    for ax, (c, lab) in zip(axes, SENSORS.items()):
        d = df.assign(load=df["load_state"].map({0: "OFF", 1: "ON"}))
        y = np.log1p(d[c]) if c == "sound" else d[c]
        sns.boxplot(x=d["load"], y=y, ax=ax, hue=d["load"], palette={"OFF": P.BLUE2, "ON": P.GREEN2}, legend=False,
                    flierprops={"markerfacecolor": P.MUTED, "markersize": 3})
        ax.set_ylabel(("log1p " if c == "sound" else "") + lab); ax.set_xlabel("MOSFET load")
    P.save(fig, C.EDA_DIR / "04_load_state.png")
    add("04_load_state.png", "Load ON vs OFF", "Does switching the physical load change the environment readings? (Mann-Whitney U results in the table.)")

    # 5 rolling statistics
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.2), sharex=True)
    for s, col in zip(sessions, P.PALETTE):
        g = df[df["session_id"] == s]
        for ax, c in zip(axes, ["temp_C", "humidity_pct"]):
            m = g[c].rolling(10, min_periods=3).mean(); sd = g[c].rolling(10, min_periods=3).std()
            ax.plot(g["t_s"], m, color=col, lw=1.4, label=f"{s} mean(10)")
            ax.fill_between(g["t_s"], m - 2 * sd, m + 2 * sd, color=col, alpha=0.15)
    axes[0].set_ylabel("Temperature [°C]"); axes[1].set_ylabel("RH [%]"); axes[1].set_xlabel("time in session [s]")
    axes[0].legend(); axes[0].set_title("Rolling mean ± 2σ (window = 10 readings ≈ 20 s)")
    P.save(fig, C.EDA_DIR / "05_rolling.png")
    add("05_rolling.png", "Rolling mean and deviation", "Operating fluctuations: widening bands mark unstable periods.")

    # 6 psychrometrics
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
    for s, col in zip(sessions, P.PALETTE):
        g = df[df["session_id"] == s]
        axes[0].plot(g["t_s"], g["temp_C"] - g["dew_point_C"], color=col, lw=1.3, label=s)
        axes[1].scatter(g["temp_C"], g["abs_hum_gm3"], s=12, color=col, alpha=0.7, label=s)
    axes[0].axhline(0, color=P.RED, ls="--", lw=1); axes[0].set_ylabel("temp − dew point [°C]")
    axes[0].set_xlabel("time in session [s]"); axes[0].set_title("Dew-point spread (0 = condensation)")
    tt = np.linspace(df["temp_C"].min() - .5, df["temp_C"].max() + .5, 50)
    from ..ml.features import abs_humidity
    axes[1].plot(tt, abs_humidity(tt, 100), color=P.RED, ls="--", lw=1, label="saturation (100 % RH)")
    axes[1].set_xlabel("Temperature [°C]"); axes[1].set_ylabel("absolute humidity [g/m³]")
    axes[1].set_title("Psychrometric view"); axes[0].legend(); axes[1].legend()
    P.save(fig, C.EDA_DIR / "06_psychrometrics.png")
    add("06_psychrometrics.png", "Psychrometrics", "Dew point and absolute humidity derived from T and RH (Magnus formula). A spread of 0 °C means the DHT22 was at condensation - a physically abnormal event (e.g. breath/moisture).")

    # 7 sound
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4))
    sns.histplot(np.log1p(df["sound"]), bins=30, ax=axes[0], color=P.GREEN)
    axes[0].set_xlabel("log1p(sound peak-to-peak)"); axes[0].set_title("Acoustic level distribution")
    for s, col in zip(sessions, P.PALETTE):
        g = df[df["session_id"] == s]
        axes[1].scatter(g["t_s"], g["sound"], s=8 + g["sound"] / 120, color=col, alpha=0.6, label=s)
        x = np.log1p(g["sound"].values); x = x - x.mean()
        acf = [1.0] + [float(np.corrcoef(x[:-k], x[k:])[0, 1]) for k in range(1, min(15, len(x) - 2))]
        axes[2].plot(range(len(acf)), acf, marker="o", ms=3, color=col, label=s)
    axes[1].axhline(4095, color=P.RED, ls=":", lw=1); axes[1].set_title("Burst timeline (4095 = ADC clipping)")
    axes[1].set_xlabel("time in session [s]"); axes[1].legend()
    axes[2].axhline(0, color=P.MUTED, lw=.8); axes[2].set_title("Autocorrelation of log sound"); axes[2].set_xlabel("lag [readings]")
    P.save(fig, C.EDA_DIR / "07_sound.png")
    add("07_sound.png", "Acoustic analysis", "Sound is bursty (short, uncorrelated events) - which is why the Edge AI uses log1p(sound).")

    # 8 electrical
    curve = pd.DataFrame(electrical.theoretical_curve())
    ev = df[(df["electrical_source"] == "backend_virtual") & (df["load_state"] == 1)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.6))
    axes[0].plot(curve["r"], curve["current_mA"], color=P.BLUE, lw=2, label="I = 3.29 V / (R + 220 Ω)")
    axes[1].plot(curve["r"], curve["power_mW"], color=P.GREEN, lw=2, label="P = 3.29 V · I")
    if len(ev):
        axes[0].scatter(ev["pot_resistance_ohm"], ev["current_mA"], s=14, color=P.AMBER, label="recorded (virtual)", zorder=3)
        axes[1].scatter(ev["pot_resistance_ohm"], ev["power_mW"], s=14, color=P.AMBER, label="recorded (virtual)", zorder=3)
    axes[0].set_xlabel("potentiometer R [Ω]"); axes[0].set_ylabel("current [mA]"); axes[0].set_title("Current vs resistance")
    axes[1].set_xlabel("potentiometer R [Ω]"); axes[1].set_ylabel("power [mW]"); axes[1].set_title("Power vs resistance")
    axes[0].legend(); axes[1].legend()
    P.save(fig, C.EDA_DIR / "08_electrical.png")
    add("08_electrical.png", "Virtual electrical characteristics", "Software-emulated (INA219 not operational): theoretical curves plus recorded backend_virtual readings.")

    # 9 anomaly distributions
    if df["ml_score"].notna().any():
        ref = reference_events(df)
        fig, axes = plt.subplots(1, 2, figsize=(12, 3.5))
        sns.histplot(df.loc[ref == 0, "ml_score"], ax=axes[0], color=P.BLUE, alpha=.6, label="normal (reference)", stat="density", bins=25)
        sns.histplot(df.loc[ref == 1, "ml_score"], ax=axes[0], color=P.RED, alpha=.6, label="event (reference)", stat="density", bins=25)
        axes[0].axvline(0, color=P.AMBER, ls="--"); axes[0].legend(); axes[0].set_title("Isolation Forest score distribution")
        axes[0].set_xlabel("anomaly score (>0 flagged)")
        axes[1].scatter(df["humidity_pct"], df["temp_rel"], c=df["ml_score"], cmap="viridis", s=16)
        axes[1].set_xlabel("RH [%]"); axes[1].set_ylabel("temp − session baseline [°C]"); axes[1].set_title("Score over feature space")
        P.save(fig, C.EDA_DIR / "09_anomalies.png")
        add("09_anomalies.png", "Anomaly distributions", "Normal vs abnormal samples. Reference events are rule-derived (RH ≥ 95 %, |ΔT| ≥ 2 °C, sound ≥ 3000), not manual labels.")

    # 10 cross-correlation
    fig, ax = plt.subplots(figsize=(7.5, 3.3))
    for s, col in zip(sessions, P.PALETTE):
        g = df[df["session_id"] == s]
        if len(g) > 30:
            lags, v = cross_corr(g["humidity_pct"].values, g["temp_C"].values)
            ax.plot(np.array(lags) * 2.016, v, color=col, marker="o", ms=3, label=s)
    ax.axvline(0, color=P.MUTED, lw=.8); ax.set_xlabel("lag of temperature behind humidity [s]")
    ax.set_ylabel("cross-correlation"); ax.set_title("Does temperature follow humidity?"); ax.legend()
    P.save(fig, C.EDA_DIR / "10_cross_correlation.png")
    add("10_cross_correlation.png", "Lagged cross-correlation", "Peak at positive lag = temperature responds after humidity (warm moist air reaching the sensor).")
    return figs


# ------------------------------------------------------------------ insights
def insights(df, sessions, tests, sql, cps) -> list[str]:
    out = []
    for s in sessions:
        g = df[df["session_id"] == s]
        dur = (g["ts_ms"].max() - g["ts_ms"].min()) / 1000
        out.append(f"{s}: {len(g)} readings over {dur:.0f} s (≈{dur / max(len(g) - 1, 1):.2f} s/sample); "
                   f"T {g['temp_C'].min():.1f}–{g['temp_C'].max():.1f} °C, RH {g['humidity_pct'].min():.1f}–{g['humidity_pct'].max():.1f} %.")
    sat = next((q for q in sql if q["name"] == "saturation_episodes"), None)
    if sat and sat["rows"]:
        r = sat["rows"][0]
        out.append(f"Longest humidity-saturation episode: {r[4]} s in {r[0]} (seq {r[1]}–{r[2]}) with temperature peaking at {r[5]} °C - "
                   "the sensor reached its dew point, i.e. moisture/breath on the DHT22, a genuinely abnormal condition.")
    for t in tests:
        verdict = "a statistically significant" if t["significant_5pct"] else "no significant"
        out.append(f"Load ON vs OFF shows {verdict} difference in {t['variable'].split(' [')[0].lower()} "
                   f"(Mann-Whitney p = {t['p_value']:.3g}, rank-biserial r = {t['rank_biserial']}).")
    clip = int((df["sound"] >= 4095).sum())
    out.append(f"Sound is bursty: median {df['sound'].median():.0f} ADC but {clip} readings clipped at 4095; "
               f"{(df['sound'] == 0).mean() * 100:.0f} % of windows were silent.")
    for s, k in cps.items():
        if k:
            g = df[df["session_id"] == s]
            out.append(f"Change-point detection split humidity in {s} into {len(k) + 1} regimes at t ≈ "
                       + ", ".join(f"{g['t_s'].iloc[i]:.0f}s" for i in k) + ".")
    return out


def run() -> dict:
    df = add_features(load_df())
    if df.empty:
        return {"status": "no_data"}
    sessions = _session_order(df)
    df = df.assign(_o=df["session_id"].map({s: i for i, s in enumerate(sessions)})).sort_values(["_o", "ts_ms"]).drop(columns="_o")
    con = build_db(df)
    sql = run_queries(con)
    con.close()
    cps = {s: change_points(df.loc[df["session_id"] == s, "humidity_pct"].values) for s in sessions}
    tests = load_tests(df)
    figs = figures(df, sessions, cps)
    spear = df[["temp_C", "humidity_pct", "sound", "load_state"]].corr(method="spearman").round(3)
    report = {
        "generated_at": storage.now_iso(),
        "rows": int(len(df)), "sessions": sessions,
        "real_channels": list(SENSORS), "emulated_channels": ["pot_resistance_ohm", "busV", "current_mA", "power_mW"],
        "descriptive": describe(df), "load_tests": tests,
        "spearman": {"columns": list(spear.columns), "matrix": spear.values.tolist()},
        "change_points": {s: [int(i) for i in k] for s, k in cps.items()},
        "sql": sql, "figures": figs, "insights": insights(df, sessions, tests, sql, cps),
        "series": {s: {c: df.loc[df["session_id"] == s, c].round(3).tolist() for c in ["t_s", "temp_C", "humidity_pct", "sound", "load_state", "dew_point_C"]}
                   for s in sessions},
    }
    (C.EDA_DIR / "eda_report.json").write_text(json.dumps(report, indent=1, default=str))
    md = ["# EDA report", f"_generated {report['generated_at']} - {report['rows']} readings, sessions: {', '.join(sessions)}_", "",
          "## Key insights", *[f"- {i}" for i in report["insights"]], "", "## Figures",
          *[f"### {f['title']}\n![{f['title']}]({f['file']})\n{f['caption']}\n" for f in figs], "## SQL analytics"]
    for q in sql:
        md += [f"### {q['title']}", "```sql", q["sql"], "```"]
        if q["rows"]:
            md += ["| " + " | ".join(q["columns"]) + " |", "|" + "---|" * len(q["columns"])]
            md += ["| " + " | ".join(str(v) for v in r) + " |" for r in q["rows"][:15]]
        md.append("")
    (C.EDA_DIR / "eda_report.md").write_text("\n".join(md), encoding="utf-8")
    return {k: report[k] for k in ("generated_at", "rows", "sessions", "insights")}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
