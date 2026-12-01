"""Aşama 1: Perspektif düzeltme.

Kilimin dört köşesi bulunur ve homografi ile düz karşıdan görünüme çevrilir.

Planlanan yöntem:
- Görsel ~1000 px'e küçültülür, Lab uzayına çevrilip bilateral filtre uygulanır.
- Ön plan maskesi iki yolla çıkarılır: (a) Canny + kapama, (b) GrabCut / 2-kümeli K-means.
- Saçaklar açma (opening) ile bastırılır. En büyük kontur → convex hull → `approxPolyDP`
  (ε çevrenin %1-5'i aralığında taranır, 4 köşe aranır).
- Köşeler kenar doğrularına `fitLine` + doğru kesişimi ile iyileştirilir.
- Yedekler: `minAreaRect`, son çare elle köşe seçimi.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def find_corners(image: np.ndarray, max_side: int = 1000) -> np.ndarray | None:
    """Kilimin 4 köşesini otomatik bulur.

    Dönüş: orijinal görsel koordinatlarında (4, 2) float32 dizi (TL, TR, BR, BL)
    ya da bulunamazsa None.
    """
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def order_corners(points: np.ndarray) -> np.ndarray:
    """Dört noktayı TL, TR, BR, BL sırasına dizer.

    Noktalar ağırlık merkezi etrafındaki açıya göre saat yönünde sıralanır, sonra x+y'si en küçük
    olan (sol üst) başa alınır. Basit toplam/fark yöntemi 45° civarı dönmelerde karışır.
    """
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
    pts = pts[np.argsort(angles)]  # görüntü koordinatında (y aşağı) artan açı = saat yönü
    start = int(np.argmin(pts.sum(axis=1)))
    return np.roll(pts, -start, axis=0)


def select_corners_manual(image: np.ndarray, cache_path: Path | None = None) -> np.ndarray:
    """Köşeleri fare ile elle seçtirir. Seçim `cache_path`'e JSON olarak kaydedilir."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def rectify(image: np.ndarray, corners: np.ndarray,
            out_size: tuple[int, int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Köşelerden homografi hesaplayıp görseli düzeltir.

    Hedef en-boy oranı karşılıklı kenar uzunluklarının ortalamasından alınır.
    Dönüş: (düzeltilmiş görsel, 3x3 homografi matrisi).
    """
    tl, tr, br, bl = order_corners(corners)
    if out_size is None:
        w = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
        h = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
        out_size = (max(int(round(w)), 1), max(int(round(h)), 1))
    w, h = out_size
    dst = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    H = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), dst)
    warped = cv2.warpPerspective(image, H, (w, h), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
    return warped, H


def corner_error(predicted: np.ndarray, truth: np.ndarray) -> float:
    """Sıralı köşeler arasındaki ortalama Öklid hatası (piksel)."""
    a, b = order_corners(predicted), order_corners(truth)
    return float(np.linalg.norm(a - b, axis=1).mean())
