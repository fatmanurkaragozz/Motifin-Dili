#!/usr/bin/env python3
"""Rapor şekilleri: işlem hattının gerçek fotoğraftaki önce/sonra görünümü (plan Adım 11).

Yalnız Commons görselleri kullanılır (satıcı görselleri raporda yayımlanmaz). Görsellerin atfı
şekil altyazısında verilir. Önce işlem hattı çalıştırılmış olmalı (outputs/<id>/).

Şekiller:
- outputs/eval/rapor_sekil_basarili.png: eğik fotoğraf → köşeler → düzeltilmiş → kuantalanmış → yeniden çizim
- outputs/eval/rapor_sekil_basarisiz.png: köşe bulma hatası örneği (fotoğraf + köşeler, düzeltilmiş)

Kullanım:
    python run_pipeline.py --image kilim_dataset/oblique/commons_185433215.jpg --id uu_185433215
    python run_pipeline.py --image kilim_dataset/oblique/commons_145591822.jpg --id uu_145591822
    python scripts/report_figures.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR  # noqa: E402

SUCCESS_ID = "uu_185433215"
FAILURE_ID = "uu_145591822"
INK = "#191919"


def _rgb(path: Path):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise SystemExit(f"Bulunamadı: {path} (önce run_pipeline.py çalıştırın)")
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


def _show(ax, im, title: str) -> None:
    ax.imshow(im)
    ax.set_axis_off()
    ax.set_title(title, loc="left", fontsize=9, color=INK, pad=4)


def success_figure(out: Path) -> None:
    import matplotlib.pyplot as plt
    d = OUTPUTS_DIR / SUCCESS_ID
    photo = _rgb(d / "01_kose.png")
    strips = [(_rgb(d / "02_duzeltilmis.png"), "(b) Perspektifi düzeltilmiş kilim"),
              (_rgb(d / "05_kuantalanmis.png"), "(c) Süzgeç + renk kuantalama"),
              (_rgb(d / "09_yeniden.png"), "(d) Morfolojik temizlik sonrası dijital yeniden çizim")]
    w = 7.0                                                    # inç; strip yükseklikleri en-boy oranından
    hs = [w * photo.shape[0] / photo.shape[1] * 0.55] + [w * s.shape[0] / s.shape[1] for s, _ in strips]
    fig = plt.figure(figsize=(w, sum(hs) + 0.3 * len(hs)), dpi=200)
    gs = fig.add_gridspec(len(hs), 1, height_ratios=hs, hspace=0.25)
    top = fig.add_subplot(gs[0])
    _show(top, photo, "(a) Fotoğraf ve otomatik bulunan köşeler (Mod A)")
    for i, (im, title) in enumerate(strips, 1):
        _show(fig.add_subplot(gs[i]), im, title)
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def failure_figure(out: Path) -> None:
    import matplotlib.pyplot as plt
    d = OUTPUTS_DIR / FAILURE_ID
    a, b = _rgb(d / "01_kose.png"), _rgb(d / "02_duzeltilmis.png")
    ra, rb = a.shape[1] / a.shape[0], b.shape[1] / b.shape[0]
    fig = plt.figure(figsize=(7.0, 7.0 / (ra + rb) + 0.4), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[ra, rb], wspace=0.04)
    _show(fig.add_subplot(gs[0]), a, "(a) Bulunan köşeler")
    _show(fig.add_subplot(gs[1]), b, "(b) Düzeltilmiş sonuç")
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> int:
    import matplotlib
    matplotlib.use("Agg")
    out_dir = OUTPUTS_DIR / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    success_figure(out_dir / "rapor_sekil_basarili.png")
    failure_figure(out_dir / "rapor_sekil_basarisiz.png")
    print(f"Yazıldı: {out_dir}/rapor_sekil_basarili.png, rapor_sekil_basarisiz.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
