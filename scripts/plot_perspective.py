#!/usr/bin/env python3
"""Perspektif ölçüm sonuçlarından rapor grafiği üretir (eval_perspective.py çıktılarını okur).

Ölçüt her grupta aynı: köşe hatası < köşegenin %1'i (çözünürlükten bağımsız). Mod A
seçilmeyen görsel başarısız sayılır.

Çıktı: outputs/eval/perspektif_karsilastirma.png

Kullanım:
    python scripts/plot_perspective.py --methods yok,duz_kenar_kontrast
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR  # noqa: E402
from src.io_utils import read_csv_rows  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
LABELS = {"yok": "Ham maske", "kontrast": "Zemin soyma", "duz_kenar": "Düz kenar",
          "duz_kenar_kontrast": "Düz kenar + kontrast (seçilen)"}
# Doğrulanmış kategorik palet (dataviz referansı, açık mod): 1 mavi, 2 turuncu
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def success(rows: list[dict]) -> tuple[float, int]:
    ok = sum(1 for r in rows if r.get("kose_hatasi_yuzde") and float(r["kose_hatasi_yuzde"]) < 1.0)
    return 100 * ok / len(rows), len(rows)


def groups(tag: str) -> list[tuple[str, float, int]]:
    syn = [r for r in read_csv_rows(EVAL_DIR / f"perspektif_sentetik_{tag}.csv") if r["beklenen_mod"] == "A"]
    real = [r for r in read_csv_rows(EVAL_DIR / f"perspektif_gercek_{tag}.csv")
            if r["koseler_kadrajda"] == "1" and r["oneri_kabul"] == "0"]
    out = []
    for name, rows in (("Sentetik: tam görünüm", [r for r in syn if r["senaryo"] == "tam"]),
                       ("Sentetik: saçaklı", [r for r in syn if r["sacak"] == "1"]),
                       ("Sentetik: zor zemin", [r for r in syn if r["senaryo"] == "zor_arka_plan"]),
                       ("Gerçek fotoğraf", real)):
        out.append((name, *success(rows)))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--methods", default="yok,duz_kenar_kontrast")
    args = p.parse_args(argv)
    methods = [m.strip() for m in args.methods.split(",")]
    data = {m: groups(m) for m in methods}
    names = [g[0] for g in data[methods[0]]]
    ns = [g[2] for g in data[methods[0]]]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    bar_h = 0.8 / len(methods)
    for i, m in enumerate(methods):
        ys = [k + (i - (len(methods) - 1) / 2) * bar_h for k in range(len(names))]
        vals = [g[1] for g in data[m]]
        ax.barh(ys, vals, height=bar_h * 0.88, color=SERIES[i], label=LABELS.get(m, m))
        for y, v in zip(ys, vals):  # değer etiketi (turuncu 3:1 altında: görünür etiket şart)
            ax.text(v + 1, y, f"%{v:.0f}", va="center", ha="left", fontsize=9, color=TEXT)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([f"{n}\n(n={c})" for n, c in zip(names, ns)], color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Başarı oranı (köşe hatası < köşegenin %1'i)", color=TEXT2)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, length=0)
    ax.set_title("Düz kenar yakalama sentetikte kazandırıyor, gerçekte fark yok",
                 loc="left", fontsize=11, color=TEXT, pad=26)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(methods), frameon=False,
              fontsize=9, labelcolor=TEXT, handlelength=1.2, borderaxespad=0.2)
    fig.text(0.01, 0.01, "Gerçek: köşesi kadrajda olan ve önerisi kullanıcıca düzeltilmiş görseller "
             "(yöntemden bağımsız doğru cevap).", fontsize=8, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = EVAL_DIR / "perspektif_karsilastirma.png"
    fig.savefig(path, facecolor="white")
    print(f"Yazıldı: {path}")
    for m in methods:
        print(m, [(n, round(v, 1), c) for n, v, c in data[m]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
