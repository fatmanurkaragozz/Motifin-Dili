"""Aşama 0: Sahne ayrıştırma (çoklu kilim).

Bir fotoğrafta birden fazla kilim varsa her birini ayrı bölge olarak bulur. Sonraki aşamalar
(perspektif A/B/C, kuantalama, motif, bilgi tabanı) her kilim için ayrı çalışır.
Tek kilim varsa akış değişmez.

Planlanan yöntem (prototip: notebooks/coklu_kilim_prototip.py, karar: docs/kararlar.md K-014):
- Doku haritası: yerel standart sapma (desenli kilim yüksek, düz duvar düşük).
- Renk sinyali: görüntü kenarlarından tahmin edilen zemin rengine Lab uzaklığı. Loş ışıkta düşük
  dokulu koyu bordürleri yakalamak için gerekli.
- Otsu eşiği → kapama + delik doldurma (motif boşlukları) → açma (saçak, etiket plakası).
- Bağlantılı bileşenler + alan filtresi → kilim adayları (soldan sağa K1..Kn).
- Her bileşen: kontur dört kenara bölünür, her kenara doğru uydurulur, köşeler doğruların kesişimi.
  Gerekirse GrabCut ile maske kenarlara kadar büyütülür.

Sınırlar: Birbirine değen/üst üste binen kilimler tek bileşen olur (watershed gelecek çalışma).
Yığılı kilimler ve desenli zemin desteklenmez.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class KilimRegion:
    index: int                              # soldan sağa sıra (K1, K2, ...)
    mask: np.ndarray                        # tam görüntü boyutunda ikili maske
    bbox: tuple[int, int, int, int]         # x, y, w, h
    corners: np.ndarray | None              # (4, 2) TL, TR, BR, BL; bulunamazsa None


def texture_map(image: np.ndarray, kernel: int = 15) -> np.ndarray:
    """Yerel standart sapma haritası (0-255)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6, K-014).")


def background_distance(image: np.ndarray) -> np.ndarray:
    """Her pikselin tahmini zemin rengine Lab uzaklığı (0-255)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6, K-014).")


def find_kilims(image: np.ndarray, min_area_ratio: float = 0.02) -> list[KilimRegion]:
    """Fotoğraftaki kilim bölgelerini bulur, soldan sağa sıralı döndürür."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6, K-014).")


def corners_from_contour(contour: np.ndarray) -> np.ndarray:
    """Konturun dört kenarına doğru uydurup kesişimlerden köşeleri hesaplar."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 6, K-014).")
