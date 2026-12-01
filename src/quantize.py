"""Aşama 2: Renk kuantalama.

K-means ile renk sayısı azaltılır ve kilimin palet haritası çıkarılır.

Planlanan yöntem:
- Algısal olarak daha düzgün olduğu için float Lab uzayında çalışılır.
- K-means ~30k piksellik örnekle eğitilir, tüm piksellere uygulanır.
- K seçimi: K = 3..12 için elbow (inertia) ve silhouette (5k örnek).
- ΔE eşiğinin altındaki kümeler birleştirilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class QuantizationResult:
    labels: np.ndarray          # (H, W) int, her pikselin palet indeksi
    palette_bgr: np.ndarray     # (K, 3) uint8
    quantized: np.ndarray       # (H, W, 3) paletle boyanmış görsel
    k: int
    scores: dict = field(default_factory=dict)  # K → {"inertia", "silhouette"}


def to_lab_float(image_bgr: np.ndarray) -> np.ndarray:
    """BGR uint8 → float32 Lab (L: 0-100, a/b: yaklaşık -128..127)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def choose_k(lab_pixels: np.ndarray, k_min: int, k_max: int,
             sample: int, seed: int) -> tuple[int, dict]:
    """Elbow + silhouette ile K seçer. (seçilen K, skor tablosu) döndürür."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def quantize(image_bgr: np.ndarray, k: int | None = None, seed: int = 42) -> QuantizationResult:
    """Görseli K renge indirger. `k=None` ise `choose_k` ile otomatik seçilir."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def merge_similar_clusters(result: QuantizationResult, delta_e: float) -> QuantizationResult:
    """Lab'da birbirine ΔE'den yakın palet renklerini tek kümede birleştirir."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")
