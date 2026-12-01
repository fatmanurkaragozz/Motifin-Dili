"""Aşama 7: Dijital yeniden oluşturma.

Temizlenmiş palet ve motif haritasından kilimin temiz dijital deseni yeniden çizilir.

Planlanan çıktılar:
- Palet renkleriyle boyanmış keskin PNG.
- Kontur + `approxPolyDP` ile vektörleştirilmiş SVG.
- Motif etiketlerinin bindirildiği görsel ve lejant.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np


def render_label_map(labels: np.ndarray, palette_bgr: np.ndarray, scale: int = 1) -> np.ndarray:
    """Etiket haritasını palet renkleriyle boyar. Büyütmede en yakın komşu kullanılır."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 8).")


def to_svg(labels: np.ndarray, palette_bgr: np.ndarray, path: Path, epsilon: float = 1.5) -> None:
    """Her renk bölgesini çokgene çevirip SVG olarak yazar."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 8).")


def overlay_motifs(image: np.ndarray, detections: list[dict]) -> np.ndarray:
    """Tanınan motiflerin kutularını ve sınıf adlarını görselin üzerine çizer."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")
