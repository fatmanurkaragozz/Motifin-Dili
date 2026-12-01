"""Aşama 3: Frekans analizi.

Dokuma dokusu spektrumda yüksek frekans tepeleri olarak, motif tekrarı ise düşük
frekans tepeleri olarak görünür.

Planlanan yöntem:
- Kenar sızıntısını azaltmak için Hann pencereli 2B FFT ve log genlik spektrumu.
- Doku gürültüsü için Gauss alçak geçiren filtre (ideal LPF ringing yaptığı için
  tercih edilmedi) veya dokuma tepelerine notch filtre.
- Motif tekrar periyodu Wiener–Khinchin ile bulunur: otokorelasyon = IFFT(|F|²).
  x ve y yönündeki tepe aralıkları piksel cinsinden periyodu verir.
"""
from __future__ import annotations

import numpy as np


def magnitude_spectrum(gray: np.ndarray) -> np.ndarray:
    """Hann pencereli FFT'nin merkezlenmiş log genlik spektrumu."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def gaussian_lowpass(image: np.ndarray, cutoff: float) -> np.ndarray:
    """Frekans uzayında Gauss alçak geçiren filtre (renkli görselde kanal kanal)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def autocorrelation(gray: np.ndarray) -> np.ndarray:
    """Normalize edilmiş 2B otokorelasyon (Wiener–Khinchin)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")


def estimate_period(gray: np.ndarray) -> tuple[float | None, float | None]:
    """Motif tekrar periyodu (px_x, px_y). Belirgin tepe yoksa None."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 7).")
