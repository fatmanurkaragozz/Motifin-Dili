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
from src.perspective import corner_error, order_corners  # noqa: E402
from src.scene import find_kilims  # noqa: E402

ANNOT_DIR = DATASET_DIR / "annotations"
COLUMNS = ["id", "dosya", "genislik", "yukseklik", "x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4",
           "durum", "oneri_hatasi_px", "tarih"]
SCREEN = (1400, 820)
WINDOW = "kose isaretleme"
LABELS = ["TL", "TR", "BR", "BL"]
COLORS = [(0, 0, 255), (0, 200, 255), (0, 255, 0), (255, 128, 0)]
HELP = "surukle | ijkl 1px | ENTER onay | t tum kare | r oneri | s atla | b geri | q cik"
MAG_R, MAG_ZOOM = 40, 4  # büyüteç: orijinalde ±40 px, en çok 4 kat (pencereye göre küçülür)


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


class Editor:
    """Tek görsel için köşe düzenleme durumu ve çizim."""

    def __init__(self, image: np.ndarray, corners: np.ndarray, header: str):
        self.image = image
        self.h, self.w = image.shape[:2]
        self.scale = min(1.0, SCREEN[0] / self.w, (SCREEN[1] - 48) / self.h)
        self.base = cv2.resize(image, None, fx=self.scale, fy=self.scale,
                               interpolation=cv2.INTER_AREA) if self.scale < 1 else image.copy()
        self.pts = corners.astype(np.float32).copy()
        self.header = header
        self.active = 0
        self.dragging = False
        self.cursor: tuple[float, float] | None = None

    def to_orig(self, x: int, y: int) -> tuple[float, float]:
        return (float(np.clip(x / self.scale, 0, self.w - 1)),
                float(np.clip(y / self.scale, 0, self.h - 1)))

    def on_mouse(self, event, x, y, flags, _param) -> None:
        if y >= self.base.shape[0]:
            return
        ox, oy = self.to_orig(x, y)
        self.cursor = (ox, oy)
        if event == cv2.EVENT_LBUTTONDOWN:
            self.active = int(np.argmin(np.linalg.norm(self.pts - [ox, oy], axis=1)))
            self.pts[self.active] = (ox, oy)
            self.dragging = True
        elif event == cv2.EVENT_MOUSEMOVE and self.dragging:
            self.pts[self.active] = (ox, oy)
        elif event == cv2.EVENT_LBUTTONUP:
            self.dragging = False

    def nudge(self, dx: float, dy: float) -> None:
        x, y = self.pts[self.active] + (dx, dy)
        self.pts[self.active] = (np.clip(x, 0, self.w - 1), np.clip(y, 0, self.h - 1))
        self.cursor = None  # büyüteç kaydırılan köşeyi göstersin

    def render(self) -> np.ndarray:
        view = self.base.copy()
        disp = (self.pts * self.scale).astype(np.int32)
        cv2.polylines(view, [disp], True, (0, 255, 0), 2, cv2.LINE_AA)
        for i, (x, y) in enumerate(disp):
            cv2.circle(view, (int(x), int(y)), 9 if i == self.active else 6, COLORS[i], -1)
            cv2.putText(view, LABELS[i], (int(x) + 8, int(y) - 8), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, COLORS[i], 2, cv2.LINE_AA)
        focus = self.cursor or tuple(self.pts[self.active])
        self._magnifier(view, focus)
        bar = np.full((48, view.shape[1], 3), 32, np.uint8)
        for row, text in enumerate((self.header, HELP)):
            cv2.putText(bar, text, (6, 18 + row * 22), cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                        (230, 230, 230), 1, cv2.LINE_AA)
        return np.vstack([view, bar])

    def _magnifier(self, view: np.ndarray, focus: tuple[float, float]) -> None:
        cx, cy = int(round(focus[0])), int(round(focus[1]))
        pad = cv2.copyMakeBorder(self.image, MAG_R, MAG_R, MAG_R, MAG_R, cv2.BORDER_CONSTANT)
        patch = pad[cy:cy + 2 * MAG_R + 1, cx:cx + 2 * MAG_R + 1]
        vh, vw = view.shape[:2]
        size = min((2 * MAG_R + 1) * MAG_ZOOM, vw // 3, vh // 3)
        zoom = size / (2 * MAG_R + 1)
        mag = cv2.resize(patch, (size, size), interpolation=cv2.INTER_NEAREST)
        for i, (px, py) in enumerate(self.pts):  # köşeleri büyüteçte de göster
            mx, my = (px - cx + MAG_R + 0.5) * zoom, (py - cy + MAG_R + 0.5) * zoom
            if 0 <= mx < size and 0 <= my < size:
                cv2.circle(mag, (int(mx), int(my)), 5, COLORS[i], 2)
        c = size // 2
        cv2.line(mag, (c, 0), (c, size), (255, 255, 255), 1)
        cv2.line(mag, (0, c), (size, c), (255, 255, 255), 1)
        cv2.rectangle(mag, (0, 0), (size - 1, size - 1), (255, 255, 255), 2)
        left = focus[0] * self.scale > vw / 2  # imlecin karşı tarafına koy
        x0 = 0 if left else vw - size
        view[0:size, x0:x0 + size] = mag


def edit(image: np.ndarray, start: np.ndarray, sugg: np.ndarray, header: str) -> tuple[str, np.ndarray]:
    """Döner: (eylem, köşeler). Eylem: tamam, atla, geri, cik."""
    ed = Editor(image, start, header)
    cv2.setMouseCallback(WINDOW, ed.on_mouse)
    step = 1.0
    while True:
        cv2.imshow(WINDOW, ed.render())
        key = cv2.waitKey(20) & 0xFF
        if key in (13, 10, 32):
            return "tamam", order_corners(ed.pts)
        if key == ord("t"):
            ed.pts = np.float32([[0, 0], [ed.w - 1, 0], [ed.w - 1, ed.h - 1], [0, ed.h - 1]])
        elif key == ord("r"):
            ed.pts = sugg.copy()
        elif key == ord("s"):
            return "atla", ed.pts
        elif key == ord("b"):
            return "geri", ed.pts
        elif key in (ord("q"), 27):
            return "cik", ed.pts
        elif key == ord("i"):
            ed.nudge(0, -step)
        elif key == ord("k"):
            ed.nudge(0, step)
        elif key == ord("j"):
            ed.nudge(-step, 0)
        elif key == ord("l"):
            ed.nudge(step, 0)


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
