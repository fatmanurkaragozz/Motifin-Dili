#!/usr/bin/env python3
"""Birden fazla kilim içeren ("çoklu" işaretli) fotoğraflardan her kilimi ayrı görsel olarak kırpar.

Akış (her fotoğraf için):
1. Fotoğraf bir pencerede açılır. Dört köşesi görünen her kilimin etrafına fareyle kutu çiz.
   Kenarda biraz pay bırak, arka plan köşe bulmaya yardım eder.
   Her kutudan sonra SPACE ya da ENTER'a bas. Bitirince ESC'ye bas.
2. Her kırpıntı ayrı pencerede gösterilir. **f** frontal, **o** oblique, **e** at.
3. Kırpıntılar `kilim_dataset/crops/commons_<pageid>_k<n>.jpg` olarak yazılır, koordinatlar
   `candidates/crops_commons.csv`'ye kaydedilir. raw/ salt okunur. Var olan kırpıntının üzerine yazılmaz.

Daha önce kırpılmış fotoğraflar atlanır (`--redo <pageid>` ile yeniden açılır).

Kullanım:
    python scripts/crop_multi.py --selection ~/Downloads/secim_commons.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import CANDIDATES_DIR, CROPS_DIR, RAW_DIR, DatasetConfig  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows, write_image  # noqa: E402

COLUMNS = ["crop_id", "pageid", "dosya", "x", "y", "w", "h", "kisa_kenar", "tur", "otomatik_karar"]
SCREEN = (1400, 850)  # pencereye sığdırma sınırı (genişlik, yükseklik)


def fit_scale(w: int, h: int) -> float:
    return min(1.0, SCREEN[0] / w, SCREEN[1] / h)


def ask_type(crop) -> str | None:
    """Kırpıntıyı gösterir. f → frontal, o → oblique, e/ESC → at."""
    s = fit_scale(crop.shape[1], crop.shape[0])
    view = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else crop
    cv2.imshow("kirpinti: f=frontal  o=oblique  e=at", view)
    while True:
        key = cv2.waitKey(0) & 0xFF
        if key == ord("f"):
            return "frontal"
        if key == ord("o"):
            return "oblique"
        if key in (ord("e"), 27):
            return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Çoklu kilim fotoğraflarından tek kilim kırpar.")
    p.add_argument("--selection", type=Path, default=CANDIDATES_DIR / "secim_commons.csv")
    p.add_argument("--redo", default="", help="Yeniden kırpılacak pageid'ler (virgülle)")
    args = p.parse_args(argv)
    cfg = DatasetConfig()

    multi = [r for r in read_csv_rows(args.selection.expanduser()) if r["karar"] == "coklu"]
    elim = {r["pageid"]: r for r in read_csv_rows(CANDIDATES_DIR / "eleme_commons.csv")}
    log_path = CANDIDATES_DIR / "crops_commons.csv"
    log = read_csv_rows(log_path) if log_path.exists() else []
    redo = {s.strip() for s in args.redo.split(",") if s.strip()}
    done = {r["pageid"] for r in log} - redo
    todo = [r for r in multi if r["pageid"] not in done]
    print(f"Çoklu işaretli: {len(multi)} · kırpılacak: {len(todo)}")
    CROPS_DIR.mkdir(parents=True, exist_ok=True)

    for i, sel in enumerate(todo, 1):
        pid = sel["pageid"]
        image = read_image(RAW_DIR / elim[pid]["dosya"])
        h, w = image.shape[:2]
        s = fit_scale(w, h)
        view = cv2.resize(image, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else image
        title = f"[{i}/{len(todo)}] #{pid}: kutu ciz, SPACE/ENTER onayla, ESC bitir"
        print(title)
        rois = cv2.selectROIs(title, view, showCrosshair=False, fromCenter=False)
        cv2.destroyWindow(title)
        n = 1 + sum(1 for r in log if r["pageid"] == pid)
        for (rx, ry, rw, rh) in rois:
            if rw < 5 or rh < 5:
                continue
            x, y = int(rx / s), int(ry / s)
            cw, ch = min(int(rw / s), w - x), min(int(rh / s), h - y)
            crop = image[y:y + ch, x:x + cw]
            tur = ask_type(crop)
            cv2.destroyAllWindows()
            if tur is None:
                continue
            while (CROPS_DIR / f"commons_{pid}_k{n}.jpg").exists():  # üzerine yazma
                n += 1
            crop_id = f"commons_{pid}_k{n}"
            write_image(CROPS_DIR / f"{crop_id}.jpg", crop)
            short = min(cw, ch)
            log.append({"crop_id": crop_id, "pageid": pid, "dosya": f"{crop_id}.jpg",
                        "x": x, "y": y, "w": cw, "h": ch, "kisa_kenar": short, "tur": tur,
                        "otomatik_karar": "gec" if short >= cfg.min_short_edge else "ele_kucuk"})
            print(f"  {crop_id} {cw}x{ch} {tur}"
                  f"{'' if short >= cfg.min_short_edge else '  ! kısa kenar < 800 (dahil edilmeyecek)'}")
            n += 1
        write_csv_rows(log_path, log, COLUMNS)  # her fotoğraftan sonra kaydet

    cv2.destroyAllWindows()
    print(f"Toplam kırpıntı: {len(log)} → {log_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
