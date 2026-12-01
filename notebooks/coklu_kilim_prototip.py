#!/usr/bin/env python3
"""Çoklu kilim ayrıştırma prototipi (deneme). src/scene.py bunun temiz hali olacak.

2026-12-01 denemesi (No 067, commons_176699663.jpg, Bergama Müzesi duvarı):
- 3/3 kilim ayrı bulundu, etiket plakaları alan filtresiyle elendi.
- K2 ve K3 köşeleri kenarlara oturdu. K1'in koyu dış bordürü loş ışıkta düşük doku verdiği için
  maskeye girmedi; düzeltilmiş görüntü yalnızca iç alanı kapsıyor. Çözüm: renk sinyali (zemine
  Lab uzaklığı) ve/veya GrabCut.

Kullanım:
    python notebooks/coklu_kilim_prototip.py <görsel> <çıktı_klasörü>
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.io_utils import read_image, write_image  # noqa: E402


def texture_mask(img: np.ndarray, k: int = 15) -> tuple[np.ndarray, np.ndarray]:
    """Yerel std haritası ve temizlenmiş ikili maske."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mean = cv2.blur(gray, (k, k))
    std = np.sqrt(np.maximum(cv2.blur(gray * gray, (k, k)) - mean * mean, 0))
    std8 = cv2.normalize(std, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, mask = cv2.threshold(std8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    se = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, se)          # motif boşluklarını kapat
    mask = (ndi.binary_fill_holes(mask > 0) * 255).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, se)           # saçak ve etiketleri sil
    return std8, mask


def side_line_corners(cnt: np.ndarray) -> np.ndarray:
    """Konturu minAreaRect kenarlarına göre dörde böl, her kenara doğru uydur, kesiştir."""
    rect = cv2.minAreaRect(cnt)
    box = cv2.boxPoints(rect)
    pts = cnt.reshape(-1, 2).astype(np.float32)
    lines = []
    for i in range(4):
        a, b = box[i], box[(i + 1) % 4]
        d = b - a
        nrm = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        dist = np.abs((pts - a) @ nrm)
        t = ((pts - a) @ d) / (d @ d)
        sel = pts[(dist < 0.04 * np.linalg.norm(d) + 8) & (t > 0.1) & (t < 0.9)]
        if len(sel) < 10:
            return box
        vx, vy, x0, y0 = cv2.fitLine(sel, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        lines.append((np.array([x0, y0]), np.array([vx, vy])))
    corners = []
    for i in range(4):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        s = np.linalg.solve(np.array([d1, -d2]).T, p2 - p1)
        corners.append(p1 + s[0] * d1)
    return np.array(corners)


def rectify(img: np.ndarray, quad: np.ndarray) -> np.ndarray:
    src = quad.astype(np.float32)
    s, dfx = src.sum(1), np.diff(src, axis=1).ravel()
    tl, br, tr, bl = src[np.argmin(s)], src[np.argmax(s)], src[np.argmin(dfx)], src[np.argmax(dfx)]
    w = int((np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2)
    h = int((np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2)
    m = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]),
                                    np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    return cv2.warpPerspective(img, m, (w, h))


def main(image_path: str, out_dir: str) -> None:
    out = Path(out_dir)
    img = read_image(image_path)
    h, w = img.shape[:2]
    _, mask = texture_mask(img)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    overlay = img.copy()
    kno = 0
    for i in sorted(range(1, n), key=lambda i: stats[i][0]):
        x, y, _, _, area = stats[i]
        if area < 0.02 * h * w:
            continue
        kno += 1
        cnts, _ = cv2.findContours(((lab == i) * 255).astype(np.uint8),
                                   cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        quad = side_line_corners(max(cnts, key=cv2.contourArea))
        cv2.polylines(overlay, [quad.astype(int)], True, (0, 255, 0), 4)
        cv2.putText(overlay, f"K{kno}", (int(x) + 15, int(y) + 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 2.2, (0, 255, 255), 5)
        write_image(out / f"K{kno}_duzeltilmis.jpg", rectify(img, quad))
    write_image(out / "algilama.jpg", overlay)
    print(f"{kno} kilim bulundu → {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
