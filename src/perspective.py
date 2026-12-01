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

import numpy as np


def find_corners(image: np.ndarray, max_side: int = 1000) -> np.ndarray | None:
    """Kilimin 4 köşesini otomatik bulur.

    Dönüş: orijinal görsel koordinatlarında (4, 2) float32 dizi (TL, TR, BR, BL)
    ya da bulunamazsa None.
    """
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def order_corners(points: np.ndarray) -> np.ndarray:
    """Dört noktayı TL, TR, BR, BL sırasına dizer."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def select_corners_manual(image: np.ndarray, cache_path: Path | None = None) -> np.ndarray:
    """Köşeleri fare ile elle seçtirir. Seçim `cache_path`'e JSON olarak kaydedilir."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def rectify(image: np.ndarray, corners: np.ndarray,
            out_size: tuple[int, int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Köşelerden homografi hesaplayıp görseli düzeltir.

    Hedef en-boy oranı karşılıklı kenar uzunluklarının ortalamasından alınır.
    Dönüş: (düzeltilmiş görsel, 3x3 homografi matrisi).
    """
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")


def corner_error(predicted: np.ndarray, truth: np.ndarray) -> float:
    """Sıralı köşeler arasındaki ortalama Öklid hatası (piksel)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6).")
