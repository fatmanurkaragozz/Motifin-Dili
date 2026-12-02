"""İşlem hattı ve rapor için küçük grafik yardımcıları (matplotlib, PNG).

Renkler doğrulanmış kategorik paletin ilk yuvasından (mavi) ve metin tonlarından gelir; tek seri
çizilen panellerde lejant yoktur, başlık seriyi adlandırır. İki farklı ölçü (inertia, silhouette)
iki ayrı panelde çizilir; çift eksen kullanılmaz.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES_1 = "#257de0"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=TEXT2, length=0)


def plot_k_selection(scores: dict, final_k: int, path: Path) -> None:
    """Dirsek (inertia) ve silhouette eğrileri; tanı K'leri işaretli, seçilen K başlıkta."""
    ks = sorted(k for k in scores if isinstance(k, int))
    if not ks:
        return
    inertia = [scores[k]["inertia"] for k in ks]
    sil = [scores[k]["silhouette"] for k in ks]
    elbow, sbest = scores.get("_dirsek"), scores.get("_silhouette_en_iyi")
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.2), dpi=130)
    for ax, ys, title, mark, label in ((axes[0], inertia, "Inertia (dirsek)", elbow, "dirsek"),
                                       (axes[1], sil, "Silhouette", sbest, "en iyi")):
        ax.plot(ks, ys, color=SERIES_1, linewidth=2, marker="o", markersize=5)
        if mark in ks:
            y = ys[ks.index(mark)]
            ax.scatter([mark], [y], s=90, facecolors="none", edgecolors=TEXT, linewidths=1.5, zorder=3)
            ax.annotate(f"{label}: K={mark}", (mark, y), xytext=(10, -14), textcoords="offset points",
                        fontsize=9, color=TEXT)
        ax.set_title(title, loc="left", fontsize=10, color=TEXT)
        ax.set_xlabel("K", color=TEXT2)
        ax.set_xticks(ks)
        _style(ax)
    fig.suptitle(f"K seçimi tanısı · seçilen K={final_k} (aşırı bölme + algısal birleştirme)",
                 x=0.01, ha="left", fontsize=10, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)
