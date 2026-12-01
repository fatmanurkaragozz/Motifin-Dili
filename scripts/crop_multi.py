#!/usr/bin/env python3
"""Birden fazla kilim içeren ("çoklu" işaretli) fotoğraflardan her kilimi ayrı görsel olarak kırpar.

Akış (her fotoğraf için):
1. Fotoğraf bir pencerede açılır. Dört köşesi görünen her kilimin etrafına fareyle kutu çiz
   (basılı tut, sürükle, bırak). Çizilen kutu ekranda numarasıyla kalır.
   Kenarda biraz pay bırak, arka plan köşe bulmaya yardım eder.
   **z** son kutuyu geri alır. Bitirince **ENTER**. **q**/ESC kaydedip çıkar.
2. Her kırpıntı aynı pencerede gösterilir. **f** frontal, **o** oblique, **e** at.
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
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import CANDIDATES_DIR, CROPS_DIR, RAW_DIR, DatasetConfig  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows, write_image  # noqa: E402

COLUMNS = ["crop_id", "pageid", "dosya", "x", "y", "w", "h", "kisa_kenar", "tur", "otomatik_karar"]
SCREEN = (1400, 800)  # pencereye sığdırma sınırı (genişlik, yükseklik)


def fit_scale(w: int, h: int) -> float:
    return min(1.0, SCREEN[0] / w, SCREEN[1] / h)


WINDOW = "kirpma"


def with_bar(view: np.ndarray, lines: list[str]) -> np.ndarray:
    bar = np.full((22 * len(lines) + 8, view.shape[1], 3), 32, np.uint8)
    for i, text in enumerate(lines):
        cv2.putText(bar, text, (6, 18 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230),
                    1, cv2.LINE_AA)
    return np.vstack([view, bar])


def ask_type(crop: np.ndarray, label: str) -> str | None:
    """Kırpıntıyı gösterir. f → frontal, o → oblique, e → at."""
    s = fit_scale(crop.shape[1], crop.shape[0])
    view = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else crop
    cv2.imshow(WINDOW, with_bar(view, [label, "f: frontal | o: oblique | e: at"]))
    while True:
        key = cv2.waitKey(0) & 0xFF
        if key == ord("f"):
            return "frontal"
        if key == ord("o"):
            return "oblique"
        if key == ord("e"):
            return None


def draw_boxes(view: np.ndarray, title: str) -> tuple[list[tuple[int, int, int, int]], bool]:
    """Fareyle kutu çizdirir; kutular ekranda kalır. Döner: (kutular, çıkış istendi mi)."""
    boxes: list[tuple[int, int, int, int]] = []
    state = {"start": None, "cur": None}

    def on_mouse(event, x, y, _flags, _param):
        x, y = int(np.clip(x, 0, view.shape[1] - 1)), int(np.clip(y, 0, view.shape[0] - 1))
        if event == cv2.EVENT_LBUTTONDOWN:
            state["start"], state["cur"] = (x, y), (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and state["start"]:
            state["cur"] = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and state["start"]:
            (x0, y0), (x1, y1) = state["start"], (x, y)
            if abs(x1 - x0) > 10 and abs(y1 - y0) > 10:
                boxes.append((min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))
            state["start"] = state["cur"] = None

    cv2.setMouseCallback(WINDOW, on_mouse)
    help_line = "surukle: kutu ciz | z: geri al | ENTER: bu fotograf bitti | q: kaydet ve cik"
    while True:
        frame = view.copy()
        for i, (x, y, w, h) in enumerate(boxes, 1):
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(frame, f"K{i}", (x + 6, y + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (0, 255, 255), 2, cv2.LINE_AA)
        if state["start"]:
            cv2.rectangle(frame, state["start"], state["cur"], (0, 200, 255), 2)
        cv2.imshow(WINDOW, with_bar(frame, [f"{title} | {len(boxes)} kutu", help_line]))
        key = cv2.waitKey(20) & 0xFF
        if key in (13, 10, 32):
            return boxes, False
        if key == ord("z") and boxes:
            boxes.pop()
        if key in (ord("q"), 27):
            return boxes, True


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
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)

    for i, sel in enumerate(todo, 1):
        pid = sel["pageid"]
        image = read_image(RAW_DIR / elim[pid]["dosya"])
        h, w = image.shape[:2]
        s = fit_scale(w, h)
        view = cv2.resize(image, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else image
        title = f"[{i}/{len(todo)}] #{pid}"
        print(title, flush=True)
        rois, quit_requested = draw_boxes(view, title)
        n = 1 + sum(1 for r in log if r["pageid"] == pid)
        for k, (rx, ry, rw, rh) in enumerate(rois, 1):
            x, y = int(rx / s), int(ry / s)
            cw, ch = min(int(rw / s), w - x), min(int(rh / s), h - y)
            crop = image[y:y + ch, x:x + cw]
            tur = ask_type(crop, f"{title} K{k}/{len(rois)}: {cw}x{ch} px")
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
                  f"{'' if short >= cfg.min_short_edge else '  ! kısa kenar < 800 (dahil edilmeyecek)'}",
                  flush=True)
            n += 1
        write_csv_rows(log_path, log, COLUMNS)  # her fotoğraftan sonra kaydet
        if quit_requested:
            break

    cv2.destroyAllWindows()
    print(f"Toplam kırpıntı: {len(log)} → {log_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
