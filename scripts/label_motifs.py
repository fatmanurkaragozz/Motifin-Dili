#!/usr/bin/env python3
"""Motif etiketleme aracı (OpenCV): düzleştirilmiş kilimlerde motif kutuları (plan Adım 9).

Görseller: `kilim_dataset/synthetic/kaynak/` (53 Commons frontal kilim, köşelerinden düzleştirilmiş,
saçaksız gövde). Satıcı görselleri dahil değil (yayımlanmaz).

Tuşlar (pencere seçiliyken):
    tık / tuş   sınıf seç: alt çubuktaki sınıf adına tıkla ya da kısayol (sonraki kutular bu sınıfta):
                1 elibelinde 2 koçboynuzu 3 kurt ağzı 4 el-parmak-tarak 5 göz 6 haç 7 yıldız
                8 çengel 9 muska 0 su yolu a akrep h hayat ağacı e küpe d diğer: 1 elibelinde 2 koçboynuzu 3 kurt ağzı
                4 el-parmak-tarak 5 göz 6 haç 7 yıldız 8 çengel 9 diğer
    fare        basılı tut + sürükle + bırak = kutu (seçili sınıfta)
    + / -       yakınlaş / uzaklaş (en çok 4 kat); i j k l: yakınken yukarı/aşağı/sola/sağa kay
    r           imlecin altındaki (yoksa son) kutunun sınıfını seçili sınıfla değiştir
    z           son kutuyu sil
    x           imlecin altındaki kutuyu sil
    ENTER / n   kaydet, sonraki görsel
    b           önceki görsel
    s           TÜM görseli atla (iki kez bas; kutuları silinir). Tek etiketi silmek için: imleç + x
    q / ESC     iki kez bas: kaydet ve çık (kaldığın yerden devam edilir); pencereyi kapatmak da kaydeder

Rehber: kilim_dataset/candidates/motif_rehberi.html (scripts/motif_guide.py).

Çıktı:
    kilim_dataset/annotations/motifler.csv        kutu başına satır (kaynak piksel koordinatı)
    kilim_dataset/annotations/motifler_durum.csv  görsel başına durum (tamam/atla) ve kutu sayısı

Kullanım:
    python scripts/label_motifs.py
    python scripts/label_motifs.py --redo commons_123
    python scripts/label_motifs.py --oneriler   # yalnız Claude önerili görselleri kontrol et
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

from src.config import DATASET_DIR, SYNTHETIC_DIR  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows  # noqa: E402
from src.motifs import MOTIF_CLASSES  # noqa: E402

ANNOT_DIR = DATASET_DIR / "annotations"
BOX_CSV = ANNOT_DIR / "motifler.csv"
STATUS_CSV = ANNOT_DIR / "motifler_durum.csv"
BOX_COLUMNS = ["id", "kutu_no", "sinif", "x", "y", "w", "h", "genislik", "yukseklik", "kaynak", "tarih"]
STATUS_COLUMNS = ["id", "durum", "kutu", "kabul", "duzeltilen", "eklenen", "reddedilen", "tarih"]
REJECT_CSV = ANNOT_DIR / "motifler_reddedilen.csv"
REJECT_COLUMNS = ["id", "sinif", "x", "y", "w", "h", "tarih"]
# Kutu kaynağı: claude_oneri (öneri, kullanıcı kabul etti), kullanici (kullanıcı çizdi),
# kullanici_duzeltme (öneri, sınıfı kullanıcı değiştirdi). Reddedilen öneriler REJECT_CSV'de.
WINDOW = "motif etiketleme"
SCREEN = (1400, 760)
SHORT = ["elibel", "koc", "kurt", "tarak", "goz", "hac", "yildiz", "cengel", "muska", "suyolu",
         "akrep", "agac", "kupe", "diger"]
KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "a", "h", "e", "d"]   # sınıf kısayolları
# Sınıf renkleri (BGR), birbirinden ayırt edilebilir tonlar
COLORS = [(232, 125, 37), (48, 114, 244), (148, 184, 0), (0, 166, 242), (172, 127, 238),
          (23, 138, 0), (226, 76, 106), (71, 70, 236), (0, 200, 200), (200, 160, 0),
          (60, 60, 200), (40, 160, 90), (180, 90, 200), (160, 160, 160)]


class Labeler:
    """Görüntü + kutular; yakınlaştırma (z) ve kaydırma (ox, oy) destekli görünüm."""

    def __init__(self, image: np.ndarray, boxes: list[dict], header: str, cls: int, totals: dict):
        self.image = image
        self.h, self.w = image.shape[:2]
        self.fit = min(SCREEN[0] / self.w, SCREEN[1] / self.h, 2.0)
        self.zoom = 1.0
        self.ox = self.oy = 0.0
        self.boxes = boxes
        self.header = header
        self.cls = cls
        self.totals = totals
        self.start = None
        self.cur = None
        self.mouse = (0, 0)
        self.class_rects: list[tuple[int, int, int, int]] = []   # alt çubukta sınıf etiketi kutuları
        self.view_h = 0
        self.quit_armed = False   # q/ESC bir kez basıldı mı
        self.skip_armed = False   # s bir kez basıldı mı (tüm kilimi atlama)

    @property
    def scale(self) -> float:
        return self.fit * self.zoom

    def view_size(self) -> tuple[float, float]:
        return min(self.w, SCREEN[0] / self.scale), min(self.h, SCREEN[1] / self.scale)

    def clamp(self) -> None:
        vw, vh = self.view_size()
        self.ox = float(np.clip(self.ox, 0, self.w - vw))
        self.oy = float(np.clip(self.oy, 0, self.h - vh))

    def zoom_by(self, f: float) -> None:
        vw, vh = self.view_size()
        cx, cy = self.ox + vw / 2, self.oy + vh / 2
        self.zoom = float(np.clip(self.zoom * f, 1.0, 4.0))
        vw, vh = self.view_size()
        self.ox, self.oy = cx - vw / 2, cy - vh / 2
        self.clamp()

    def pan(self, dx: float, dy: float) -> None:
        vw, vh = self.view_size()
        self.ox += dx * vw / 3
        self.oy += dy * vh / 3
        self.clamp()

    def to_img(self, x: int, y: int) -> tuple[float, float]:
        return self.ox + x / self.scale, self.oy + y / self.scale

    def to_view(self, x: float, y: float) -> tuple[int, int]:
        return int((x - self.ox) * self.scale), int((y - self.oy) * self.scale)

    def on_mouse(self, event, x, y, _flags, _param):
        if y >= self.view_h and self.view_h > 0:          # alt çubuk: sınıfa tıklayarak seç
            if event == cv2.EVENT_LBUTTONDOWN:
                by = y - self.view_h
                for i, (x0, x1, y0, y1) in enumerate(self.class_rects):
                    if x0 <= x <= x1 and y0 <= by <= y1:
                        self.cls = i
            self.start = self.cur = None
            return
        vw, vh = self.view_size()
        x = int(np.clip(x, 0, vw * self.scale - 1))
        y = int(np.clip(y, 0, vh * self.scale - 1))
        self.mouse = (x, y)
        if event == cv2.EVENT_LBUTTONDOWN:
            self.start, self.cur = (x, y), (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and self.start:
            self.cur = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and self.start:
            (x0, y0), (x1, y1) = self.to_img(*self.start), self.to_img(x, y)
            if abs(x1 - x0) * self.scale > 6 and abs(y1 - y0) * self.scale > 6:
                self.boxes.append({"sinif": MOTIF_CLASSES[self.cls], "x": int(min(x0, x1)),
                                   "y": int(min(y0, y1)), "w": int(abs(x1 - x0)), "h": int(abs(y1 - y0)),
                                   "kaynak": "kullanici"})
            self.start = self.cur = None

    def box_under_mouse(self) -> int | None:
        mx, my = self.to_img(*self.mouse)
        hits = [i for i, b in enumerate(self.boxes)
                if b["x"] <= mx <= b["x"] + b["w"] and b["y"] <= my <= b["y"] + b["h"]]
        return min(hits, key=lambda i: self.boxes[i]["w"] * self.boxes[i]["h"]) if hits else None

    def render(self) -> np.ndarray:
        vw, vh = self.view_size()
        x0, y0 = int(self.ox), int(self.oy)
        crop = self.image[y0:int(y0 + vh), x0:int(x0 + vw)]
        out_w, out_h = max(1, int(crop.shape[1] * self.scale)), max(1, int(crop.shape[0] * self.scale))
        view = cv2.resize(crop, (out_w, out_h),
                          interpolation=cv2.INTER_AREA if self.scale < 1 else cv2.INTER_NEAREST)
        for b in self.boxes:
            ci = MOTIF_CLASSES.index(b["sinif"])
            p0 = self.to_view(b["x"], b["y"])
            p1 = self.to_view(b["x"] + b["w"], b["y"] + b["h"])
            cv2.rectangle(view, p0, p1, COLORS[ci], 2)
            text = SHORT[ci] + ("?" if b.get("kaynak") == "claude_oneri" else "")   # ? = öneri
            for col, th in (((255, 255, 255), 3), (COLORS[ci], 1)):
                cv2.putText(view, text, (p0[0] + 2, p0[1] + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                            col, th, cv2.LINE_AA)
        if self.start:
            cv2.rectangle(view, self.start, self.cur, COLORS[self.cls], 1)
        width = max(view.shape[1], 900)
        self.view_h = view.shape[0]
        self.class_rects = []
        bar = np.full((96, width, 3), 32, np.uint8)
        x, row = 6, 0
        for i, name in enumerate(SHORT):
            label = f"{KEYS[i]} {name} ({self.totals.get(MOTIF_CLASSES[i], 0)})"
            (tw, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            if x + tw + 8 > width:                   # sığmazsa ikinci satıra geç
                x, row = 6, row + 1
            y0 = 4 + row * 26
            if i == self.cls:
                cv2.rectangle(bar, (x - 4, y0), (x + tw + 4, y0 + 22), COLORS[i], -1)
            cv2.putText(bar, label, (x, y0 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (240, 240, 240), 1, cv2.LINE_AA)
            self.class_rects.append((x - 4, x + tw + 4, y0, y0 + 22))
            x += tw + 14
        zoom = f"yakinlik x{self.zoom:.1f}" + (" (ijkl: gez)" if self.zoom > 1 else "")
        if self.quit_armed or self.skip_armed:
            msg = ("Cikmak icin q/ESC'ye TEKRAR bas (kaydedilir). Devam etmek icin baska bir tusa bas."
                   if self.quit_armed else
                   "TUM KILIMI atlamak icin s'ye TEKRAR bas (kutular silinir!). Tek etiket icin: imlec + x.")
            cv2.rectangle(bar, (0, 66), (width, 96), (40, 40, 180), -1)
            cv2.putText(bar, msg, (6, 86), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            return np.vstack([view, bar]) if view.shape[1] == width else np.vstack(
                [np.hstack([view, np.full((view.shape[0], width - view.shape[1], 3), 32, np.uint8)]), bar])
        cv2.putText(bar, f"{self.header} | {len(self.boxes)} kutu | {zoom} | sinif: tikla ya da kisayol | +/-: yakinlas  r: sinif "
                         "degistir  z: geri al  x: imlecteki kutuyu sil  ENTER: sonraki  b: geri  s: kilimi atla  q: cik",
                    (6, 84), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1, cv2.LINE_AA)
        if view.shape[1] < width:
            view = np.hstack([view, np.full((view.shape[0], width - view.shape[1], 3), 32, np.uint8)])
        return np.vstack([view, bar])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Motif etiketleme aracı.")
    p.add_argument("--redo", default="", help="Yeniden açılacak id'ler (virgülle)")
    p.add_argument("--oneriler", action="store_true",
                   help="Yalnızca Claude önerisi olan ve henüz onaylanmamış görselleri aç")
    args = p.parse_args(argv)

    images = sorted((SYNTHETIC_DIR / "kaynak").glob("*.jpg"))
    ANNOT_DIR.mkdir(parents=True, exist_ok=True)
    all_boxes = read_csv_rows(BOX_CSV) if BOX_CSV.exists() else []
    status = {r["id"]: r for r in read_csv_rows(STATUS_CSV)} if STATUS_CSV.exists() else {}
    redo = {s.strip() for s in args.redo.split(",") if s.strip()}
    rejected = read_csv_rows(REJECT_CSV) if REJECT_CSV.exists() else []
    suggested = {b["id"] for b in all_boxes if b.get("kaynak") == "claude_oneri"}
    todo = [p for p in images if p.stem not in status or p.stem in redo]
    if args.oneriler:
        todo = [p for p in todo if p.stem in suggested]
    print(f"{len(images)} görsel · etiketlenecek: {len(todo)} · tamam: "
          f"{sum(r['durum'] == 'tamam' for r in status.values())} → {BOX_CSV.relative_to(ROOT)}",
          flush=True)
    if not todo:
        return 0

    def save():
        write_csv_rows(BOX_CSV, all_boxes, BOX_COLUMNS)
        write_csv_rows(REJECT_CSV, rejected, REJECT_COLUMNS)
        write_csv_rows(STATUS_CSV, sorted(status.values(), key=lambda r: r["id"]), STATUS_COLUMNS)

    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cls, i = 0, 0
    while 0 <= i < len(todo):
        path = todo[i]
        sid = path.stem
        image = read_image(path)
        boxes = [{**{k: (int(v) if k in "xywh" else v) for k, v in b.items() if k in ("sinif", "x", "y", "w", "h")},
                  "kaynak": b.get("kaynak") or "kullanici"}
                 for b in all_boxes if b["id"] == sid]
        dropped: list[dict] = []
        totals: dict = {}
        for b in all_boxes:
            if b["id"] != sid:
                totals[b["sinif"]] = totals.get(b["sinif"], 0) + 1
        lab = Labeler(image, boxes, f"[{i + 1}/{len(todo)}] {sid}", cls, totals)
        cv2.setMouseCallback(WINDOW, lab.on_mouse)
        action = None
        while action is None:
            live = dict(totals)
            for b in lab.boxes:
                live[b["sinif"]] = live.get(b["sinif"], 0) + 1
            lab.totals = live
            cv2.imshow(WINDOW, lab.render())
            key = cv2.waitKey(20) & 0xFF
            try:                                         # pencere kırmızı düğmeyle kapatıldıysa kaydet, çık
                closed = cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1
            except cv2.error:
                closed = True
            if closed:
                action = "cik"
                break
            if key != 255 and key not in (ord("q"), 27):
                lab.quit_armed = False
            if key != 255 and key != ord("s"):
                lab.skip_armed = False
            if key in (ord("+"), ord("=")):
                lab.zoom_by(1.5)
            elif key == ord("-"):
                lab.zoom_by(1 / 1.5)
            elif key in (ord("i"), ord("k"), ord("j"), ord("l")):
                lab.pan(*{"i": (0, -1), "k": (0, 1), "j": (-1, 0), "l": (1, 0)}[chr(key)])
            elif chr(key) in KEYS:
                lab.cls = cls = KEYS.index(chr(key))
            elif key == ord("r") and lab.boxes:
                hit = lab.box_under_mouse()
                target = lab.boxes[hit if hit is not None else -1]
                if target["sinif"] != MOTIF_CLASSES[lab.cls]:
                    target["sinif"] = MOTIF_CLASSES[lab.cls]
                    if target["kaynak"] == "claude_oneri":
                        target["kaynak"] = "kullanici_duzeltme"
            elif key == ord("z") and lab.boxes:
                dropped.append(lab.boxes.pop())
            elif key == ord("x"):
                hit = lab.box_under_mouse()
                if hit is not None:
                    dropped.append(lab.boxes.pop(hit))
            elif key in (13, 10, ord("n")):
                action = "tamam"
            elif key == ord("b"):
                action = "geri"
            elif key == ord("s"):                        # tüm kilimi atlar: iki kez basılmalı
                if lab.skip_armed:
                    action = "atla"
                else:
                    lab.skip_armed = True
            elif key in (ord("q"), 27):                  # yanlışlıkla çıkmasın: iki kez bas
                if lab.quit_armed:
                    action = "cik"
                else:
                    lab.quit_armed = True
        # kaydet (çıkışta da bu görselin kutuları korunur)
        all_boxes[:] = [b for b in all_boxes if b["id"] != sid]
        today = date.today().isoformat()
        reviewed = action == "tamam"
        keep = lab.boxes if action != "atla" else []
        if not reviewed and action in ("cik", "geri"):
            # onaylanmadan çıkıldı: öneriler öneri olarak kalır, silinenler geri gelir
            keep = lab.boxes + [b for b in dropped if b["kaynak"] == "claude_oneri"]
            dropped = []
        for n, b in enumerate(keep, 1):
            all_boxes.append({"id": sid, "kutu_no": n, **b, "genislik": lab.w, "yukseklik": lab.h,
                              "tarih": today})
        for b in dropped:
            if b["kaynak"] in ("claude_oneri", "kullanici_duzeltme"):
                rejected.append({"id": sid, **{k: b[k] for k in ("sinif", "x", "y", "w", "h")}, "tarih": today})
        counts = {"kabul": sum(b["kaynak"] == "claude_oneri" for b in keep),
                  "duzeltilen": sum(b["kaynak"] == "kullanici_duzeltme" for b in keep),
                  "eklenen": sum(b["kaynak"] == "kullanici" for b in keep),
                  "reddedilen": sum(1 for b in dropped if b["kaynak"] in ("claude_oneri", "kullanici_duzeltme"))}
        if action == "atla":
            status[sid] = {"id": sid, "durum": "atla", "kutu": 0, **counts, "tarih": today}
        elif reviewed:
            status[sid] = {"id": sid, "durum": "tamam", "kutu": len(keep), **counts, "tarih": today}
        save()
        if action == "cik":
            break
        i = max(0, i - 1) if action == "geri" else i + 1
        if action not in ("geri", "cik") and sid in status:
            st = status[sid]
            print(f"  {sid}: {st['durum']} ({st['kutu']} kutu; kabul {st['kabul']}, düzeltilen "
                  f"{st['duzeltilen']}, eklenen {st['eklenen']}, reddedilen {st['reddedilen']})", flush=True)
    cv2.destroyAllWindows()
    done = [r for r in status.values() if r["durum"] == "tamam"]
    per = {}
    for b in all_boxes:
        per[b["sinif"]] = per.get(b["sinif"], 0) + 1
    print(f"Etiketli görsel: {len(done)} · kutu: {len(all_boxes)} · sınıf: {per}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
