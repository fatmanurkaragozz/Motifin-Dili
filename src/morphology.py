"""Aşama 4: Morfolojik işlemler.

Kuantalanmış etiket haritasındaki motif bölgeleri temizlenir ve birbirinden ayrılır.

Planlanan yöntem:
- Her renk için ikili maske çıkarılır.
- Açma ile kırıntılar silinir, kapama ile boşluklar doldurulur. Çekirdek boyutu
  dokuma periyoduna göre seçilir.
- Alternatif olarak etiket haritasına çoğunluk (mode) filtresi uygulanır.
- Delikler doldurulur, `connectedComponentsWithStats` ile bileşenler çıkarılır
  ve alana göre filtrelenir.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Component:
    label: int                          # palet indeksi (renk)
    bbox: tuple[int, int, int, int]     # x, y, w, h
    area: int
    centroid: tuple[float, float]
    mask: np.ndarray                    # bbox içindeki ikili maske


def color_masks(labels: np.ndarray) -> dict[int, np.ndarray]:
    """Her palet rengi için ikili maske."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 8).")


def clean_label_map(labels: np.ndarray, kernel_size: int) -> np.ndarray:
    """Açma/kapama ve çoğunluk filtresi ile etiket haritasını temizler."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 8).")


def extract_components(labels: np.ndarray, min_area: int) -> list[Component]:
    """Bağlantılı bileşen analizi. `min_area`'dan küçük bileşenler atılır."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 8).")
