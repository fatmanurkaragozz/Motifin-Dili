#!/usr/bin/env python3
"""Uçtan uca önce/sonra panelleri (rapor görselleri).

Her fotoğraf işlem hattından geçirilir; satır başına: fotoğraf (+ bulunan köşe ya da Mod C),
düzeltilmiş, kuantalanmış, yeniden çizim. Çoklu kilim fotoğrafında sahne ve kilim başına yeniden
çizim ayrı panele çizilir.

Çıktı: outputs/eval/<ad>_panel.jpg (+ <ad>_coklu.jpg); varsayılan ad `uctan_uca`

Kullanım:
    python scripts/make_panels.py kilim_dataset/oblique/a.png:uu_a kilim_dataset/kismi/b.jpg:uu_b
    python scripts/make_panels.py --skip-run ...   # işlem hattını yeniden çalıştırma
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR  # noqa: E402
from src.io_utils import read_image, write_image  # noqa: E402

H = 300
GAP = 8
WHITE = (255, 255, 255)


def fit(im: np.ndarray) -> np.ndarray:
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    return cv2.resize(im, (max(1, int(im.shape[1] * H / im.shape[0])), H), interpolation=cv2.INTER_AREA)


def label(im: np.ndarray, text: str) -> np.ndarray:
    im = im.copy()
    cv2.rectangle(im, (0, 0), (im.shape[1], 24), WHITE, -1)
    cv2.putText(im, text, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (25, 25, 25), 1, cv2.LINE_AA)
    return im


def hstack(tiles: list[np.ndarray]) -> np.ndarray:
    parts = []
    for t in tiles:
        parts += [t, np.full((t.shape[0], GAP, 3), 255, np.uint8)]
    return np.hstack(parts[:-1])


def vstack(rows: list[np.ndarray]) -> np.ndarray:
    w = max(r.shape[1] for r in rows)
    rows = [np.hstack([r, np.full((r.shape[0], w - r.shape[1], 3), 255, np.uint8)]) for r in rows]
    parts = []
    for r in rows:
        parts += [r, np.full((GAP, w, 3), 255, np.uint8)]
    return np.vstack(parts[:-1])


def row_for(src: Path, out: Path) -> np.ndarray:
    first = out / "01_kose.png"
    head = label(fit(read_image(first)), "1 fotograf + kose") if first.exists() \
        else label(fit(read_image(src)), "1 fotograf (Mod C)")
    return hstack([head,
                   label(fit(read_image(out / "02_duzeltilmis.png")), "2 duzeltilmis"),
                   label(fit(read_image(out / "05_kuantalanmis.png")), "3 kuantalanmis"),
                   label(fit(read_image(out / "09_yeniden.png")), "4 yeniden cizim")])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cases", nargs="+", help="görsel_yolu:çıktı_id")
    p.add_argument("--skip-run", action="store_true")
    p.add_argument("--name", default="uctan_uca", help="Çıktı adı öneki: outputs/eval/<ad>_panel.jpg, <ad>_coklu.jpg")
    args = p.parse_args(argv)
    rows, multi = [], []
    for case in args.cases:
        src, oid = case.rsplit(":", 1)
        out = OUTPUTS_DIR / oid
        if not args.skip_run:
            subprocess.run([sys.executable, str(ROOT / "run_pipeline.py"), "--image", src, "--id", oid],
                           check=True, stdout=subprocess.DEVNULL)
        if (out / "00_sahne.png").exists():
            tiles = [label(fit(read_image(out / "00_sahne.png")), "sahne")]
            for k in sorted(out.glob("k*/09_yeniden.png")):
                tiles.append(label(fit(read_image(k)), f"{k.parent.name.upper()} yeniden"))
            multi.append(hstack(tiles))
        else:
            rows.append(row_for(Path(src), out))
    (OUTPUTS_DIR / "eval").mkdir(parents=True, exist_ok=True)
    if rows:
        write_image(OUTPUTS_DIR / "eval" / f"{args.name}_panel.jpg", vstack(rows))
    if multi:
        write_image(OUTPUTS_DIR / "eval" / f"{args.name}_coklu.jpg", vstack(multi))
    print(f"panel: {len(rows)} satır, çoklu: {len(multi)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
