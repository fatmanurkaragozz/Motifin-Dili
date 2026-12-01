#!/usr/bin/env python3
"""Kilim köşelerini elle doğrulama aracı (sentetik verinin ve ölçümün doğru cevabı).

Her görselde otomatik köşe önerisi (src/scene.py) gösterilir. Doğruysa ENTER, değilse köşeyi
sürükleyip düzelt. Köşe = kilimin dokuma gövdesinin köşesi; SAÇAKLAR HARİÇ.

Tuşlar (pencere seçiliyken):
    fare        en yakın köşeyi tıklanan yere taşır, basılı tutup sürükle
    i j k l     son seçilen köşeyi 1 piksel yukarı / sola / aşağı / sağa kaydırır
    ENTER/SPACE onayla, sonrakine geç
    t           tüm kare: köşeler görüntünün köşeleri olur (kilim kareyi dolduruyorsa)
    r           otomatik öneriye geri dön
    s           atla (köşeler belirsiz, bu görsel sentetiğe girmez)
    b           önceki görsele dön
    q / ESC     kaydet ve çık (kaldığın yerden devam edilir)

Büyüteç: imlecin çevresi orijinal çözünürlükte 4 kat büyütülmüş gösterilir.

Çıktı: `kilim_dataset/annotations/corners_<tur>.csv` (orijinal piksel koordinatı, TL TR BR BL).
`oneri_hatasi_px` sütunu otomatik önerinin doğru cevaptan ortalama sapmasıdır; bu, köşe bulma
yönteminin gerçek frontal görsellerdeki ilk ölçümüdür.

Kullanım:
    python scripts/mark_corners.py                  # frontal
    python scripts/mark_corners.py --tur oblique
    python scripts/mark_corners.py --redo commons_123,commons_456
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, METADATA_CSV  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows  # noqa: E402
from src.corner_ui import WINDOW, edit  # noqa: E402
from src.perspective import corner_error, order_corners  # noqa: E402
from src.scene import find_kilims  # noqa: E402

ANNOT_DIR = DATASET_DIR / "annotations"
COLUMNS = ["id", "dosya", "genislik", "yukseklik", "x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4",
           "durum", "oneri_hatasi_px", "tarih"]
def suggest(image: np.ndarray) -> np.ndarray:
    """Otomatik öneri: en büyük kilim bölgesinin köşeleri; yoksa görüntünün köşeleri."""
    h, w = image.shape[:2]
    full = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    regions = find_kilims(image)
    if not regions:
        return full
    best = max(regions, key=lambda r: r.bbox[2] * r.bbox[3])
    pts = order_corners(best.corners)
    pts[:, 0] = np.clip(pts[:, 0], 0, w - 1)
    pts[:, 1] = np.clip(pts[:, 1], 0, h - 1)
    return pts


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Kilim köşelerini elle doğrular.")
    p.add_argument("--tur", default="frontal", choices=["frontal", "oblique", "kismi"])
    p.add_argument("--redo", default="", help="Yeniden açılacak id'ler (virgülle)")
    args = p.parse_args(argv)

    items = [r for r in read_csv_rows(METADATA_CSV) if r["tur"] == args.tur]
    out_path = ANNOT_DIR / f"corners_{args.tur}.csv"
    ANNOT_DIR.mkdir(parents=True, exist_ok=True)
    done = {r["id"]: r for r in read_csv_rows(out_path)} if out_path.exists() else {}
    redo = {s.strip() for s in args.redo.split(",") if s.strip()}
    todo = [r for r in items if r["id"] not in done or r["id"] in redo]
    print(f"{args.tur}: {len(items)} görsel · işaretlenecek: {len(todo)} → {out_path.relative_to(ROOT)}")
    if not todo:
        return 0

    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    i = 0
    while 0 <= i < len(todo):
        row = todo[i]
        image = read_image(DATASET_DIR / row["dosya"])
        h, w = image.shape[:2]
        sugg = suggest(image)
        prev = done.get(row["id"])
        start = (np.float32([[float(prev[f"x{k}"]), float(prev[f"y{k}"])] for k in range(1, 5)])
                 if prev and prev.get("x1") else sugg)
        header = f"[{i + 1}/{len(todo)}] {row['id']}"
        action, pts = edit(image, start, sugg, header)
        if action == "cik":
            break
        if action == "geri":
            i = max(0, i - 1)
            continue
        rec = {"id": row["id"], "dosya": row["dosya"], "genislik": w, "yukseklik": h,
               "tarih": date.today().isoformat()}
        if action == "atla":
            rec["durum"] = "atla"
        else:
            full = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
            rec["durum"] = "tum_kare" if np.abs(pts - full).max() <= 1 else "tamam"
            for k, (x, y) in enumerate(pts, 1):
                rec[f"x{k}"], rec[f"y{k}"] = round(float(x), 1), round(float(y), 1)
            rec["oneri_hatasi_px"] = round(corner_error(sugg, pts), 1)
        done[row["id"]] = rec
        write_csv_rows(out_path, sorted(done.values(), key=lambda r: r["id"]), COLUMNS)
        note = "" if rec["durum"] == "atla" else f" (öneri sapması {rec['oneri_hatasi_px']} px)"
        print(f"  {row['id']}: {rec['durum']}{note}")
        i += 1

    cv2.destroyAllWindows()
    stats = [r for r in done.values() if r.get("durum") in ("tamam", "tum_kare")]
    print(f"Kaydedildi: {len(done)} satır ({len(stats)} köşeli) → {out_path.relative_to(ROOT)}")
    if stats:
        errs = sorted(float(r["oneri_hatasi_px"]) for r in stats)
        print(f"Otomatik öneri sapması: medyan {errs[len(errs) // 2]:.1f} px, "
              f"<10 px olan {sum(e < 10 for e in errs)}/{len(errs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
