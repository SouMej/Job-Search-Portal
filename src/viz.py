"""Style graphique commun : graphiques sobres et lisibles, mêmes couleurs partout."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GREY, TEXT, TEXT2, GRID = "#b4b4b4", "#191919", "#666666", "#e6e6e6"
SERIES = [BLUE, ORANGE, AQUA]          # au plus 3 couleurs sur un nuage de points

FIG_DIR = Path(__file__).resolve().parent.parent / "reports" / "figures"


def setup():
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": GREY, "axes.labelcolor": TEXT2, "axes.titlecolor": TEXT,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "xtick.color": TEXT2, "ytick.color": TEXT2, "font.size": 10,
        "legend.frameon": False,
    })


def save(fig, name: str):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{name}.png")


def barh(ax, series, color=BLUE, fmt="{:.0f}", title=None, xlabel=None):
    """Barres horizontales triées, valeur écrite au bout de chaque barre."""
    s = series.sort_values()
    bars = ax.barh(s.index.astype(str), s.values, color=color, height=0.7)
    for b, v in zip(bars, s.values):
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, " " + fmt.format(v),
                va="center", fontsize=8.5, color=TEXT2)
    ax.grid(axis="y", visible=False)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title)
    if xlabel:
        ax.set_xlabel(xlabel)
    return ax
