"""ML figures: score timelines, detector comparison, confusion matrices."""
from __future__ import annotations

import numpy as np
import matplotlib.pyplot as plt

from .. import config as C
from .. import plotstyle as P
from . import edge_port
from .features import add_features, load_df, reference_events


def make_all(report: dict) -> list[str]:
    P.apply()
    out = []
    df = add_features(load_df()).sort_values(["session_id", "ts_ms"])
    env = report.get("environment", {})

    # 1. anomaly-score timeline per session
    sessions = list(df["session_id"].unique())
    fig, axes = plt.subplots(len(sessions), 1, figsize=(11, 2.6 * len(sessions)), squeeze=False)
    for ax, s in zip(axes[:, 0], sessions):
        g = df[df["session_id"] == s]
        ref = reference_events(g).values
        t = g["t_s"].values
        for i in np.where(ref == 1)[0]:
            ax.axvspan(t[i] - 1, t[i] + 1, color=P.AMBER, alpha=0.12, lw=0)
        ax.plot(t, g["ml_score"], color=P.BLUE, lw=1.4, label="Isolation Forest score")
        edge = edge_port.replay(g)
        es = np.array([e[2] for e in edge])
        ax2 = ax.twinx()
        ax2.plot(t, es, color=P.GREEN, lw=1, alpha=0.8, label="Edge AI max |z|")
        ax2.axhline(edge_port.THRESHOLD, color=P.GREEN2, ls=":", lw=1)
        ax2.set_ylabel("edge |z|", color=P.GREEN)
        ax2.grid(False)
        ax.axhline(0, color=P.RED, ls="--", lw=1)
        ax.set_title(f"{s}: anomaly scores (amber = reference events)")
        ax.set_xlabel("time in session [s]")
        ax.set_ylabel("IF score (>0 = anomaly)", color=P.BLUE)
    fig.legend(loc="upper right", fontsize=8)
    P.save(fig, C.ML_DIR / "ml_score_timeline.png"); out.append("ml_score_timeline.png")

    comp = env.get("comparison")
    if comp:
        names = list(comp)
        fig, ax = plt.subplots(figsize=(8.5, 3.6))
        x = np.arange(len(names))
        for j, (m, col) in enumerate([("precision", P.BLUE), ("recall", P.GREEN), ("f1", P.AMBER)]):
            ax.bar(x + (j - 1) * 0.26, [comp[n][m] for n in names], 0.26, label=m, color=col)
        ax.set_xticks(x, [n.replace(" (", "\n(") for n in names], fontsize=8)
        ax.set_ylim(0, 1.05)
        ax.set_title("Detector comparison on held-out session(s)")
        ax.legend()
        P.save(fig, C.ML_DIR / "ml_comparison.png"); out.append("ml_comparison.png")

        fig, axes = plt.subplots(1, len(names), figsize=(3.0 * len(names), 2.9))
        for ax, n in zip(np.atleast_1d(axes), names):
            cm = np.array(comp[n]["confusion"])
            ax.imshow(cm, cmap="Blues")
            for (i, j), v in np.ndenumerate(cm):
                ax.text(j, i, v, ha="center", va="center", color="white", fontsize=12, fontweight="bold")
            ax.set_xticks([0, 1], ["pred 0", "pred 1"]); ax.set_yticks([0, 1], ["true 0", "true 1"])
            ax.set_title(n.split(" (")[0], fontsize=9); ax.grid(False)
        P.save(fig, C.ML_DIR / "ml_confusion.png"); out.append("ml_confusion.png")
    return out
