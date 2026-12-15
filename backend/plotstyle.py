"""Shared dark theme for all generated figures (matches the dashboard palette)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BG, PANEL, GRID = "#121418", "#191d23", "#2a2f37"
TEXT, MUTED = "#d0d6de", "#8a939e"
BLUE, BLUE2 = "#3b78c4", "#264f86"
GREEN, GREEN2 = "#3aa06b", "#24704a"
AMBER, RED, VIOLET = "#c99a2e", "#c8504b", "#7d6bc4"
PALETTE = [BLUE, GREEN, AMBER, VIOLET, RED, "#4fa3a8"]


def apply():
    plt.rcParams.update({
        "figure.facecolor": BG, "axes.facecolor": PANEL, "savefig.facecolor": BG,
        "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "axes.titlecolor": TEXT,
        "xtick.color": MUTED, "ytick.color": MUTED, "text.color": TEXT, "grid.color": GRID,
        "axes.grid": True, "grid.linewidth": 0.6, "axes.titleweight": "bold", "axes.titlesize": 11,
        "font.size": 9, "legend.facecolor": PANEL, "legend.edgecolor": GRID, "legend.fontsize": 8,
        "axes.prop_cycle": matplotlib.cycler(color=PALETTE), "figure.dpi": 110,
    })


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
