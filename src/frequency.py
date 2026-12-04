"""Aşama 3: Frekans analizi (kararlar K-018).

Dokuma dokusu (çözgü/atkı iplikleri) ve gürültü spektrumda yüksek frekanslarda, motif tekrarı
düşük frekans tepeleri olarak görünür.

Yöntem:
- Kenar sızıntısını azaltmak için Hann pencereli 2B FFT ve merkezlenmiş log genlik spektrumu.
- Gauss alçak geçiren filtre frekans uzayında uygulanır: H(f) = exp(-f² / (2 f0²)), f döngü/piksel.
  İdeal (keskin) alçak geçiren filtre halka (ringing) yaptığı için tercih edilmedi. Gauss filtresi
  konvolüsyon teoremi gereği uzamsal Gauss bulanıklığına eşdeğerdir: σ_uzamsal = 1 / (2π f0).
  Görüntü sınırında döngüsel sarmayı önlemek için yansıtmalı dolgu yapılır.
- Motif tekrar aralığı Wiener–Khinchin ile bulunur: otokorelasyon = IFFT(|F|²). Döngüsel
  karışmayı önlemek için sıfır dolgu yapılır. Eksen boyunca merkez tepeden sonraki ilk belirgin
  tepe periyodu (px) verir.
"""
from __future__ import annotations

import numpy as np

AUTO_SIGMA_RATIO = 0.0015      # otomatik süzgeç: σ = √(genişlik × yükseklik) × oran (px)
AUTO_SIGMA_RANGE = (1.0, 4.0)


def _gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 3:
        b, g, r = (image[..., i].astype(np.float32) for i in range(3))
        return 0.114 * b + 0.587 * g + 0.299 * r
    return image.astype(np.float32)


def magnitude_spectrum(gray: np.ndarray) -> np.ndarray:
    """Hann pencereli FFT'nin merkezlenmiş log genlik spektrumu (float, log(1 + |F|))."""
    g = _gray(gray)
    g = g - g.mean()
    window = np.outer(np.hanning(g.shape[0]), np.hanning(g.shape[1])).astype(np.float32)
    F = np.fft.fftshift(np.fft.fft2(g * window))
    return np.log1p(np.abs(F)).astype(np.float32)


def spectrum_image(gray: np.ndarray) -> np.ndarray:
    """Görselleştirme için 0-255 spektrum (en parlak %0,5 kırpılır)."""
    s = magnitude_spectrum(gray)
    hi = np.percentile(s, 99.5)
    lo = np.percentile(s, 1)
    return (np.clip((s - lo) / max(hi - lo, 1e-6), 0, 1) * 255).astype(np.uint8)


def sigma_to_cutoff(sigma_px: float) -> float:
    """Uzamsal Gauss σ (px) → eşdeğer frekans uzayı kesimi f0 (döngü/piksel)."""
    return 1.0 / (2 * np.pi * sigma_px)


def auto_sigma(shape: tuple[int, ...]) -> float:
    """Görüntü boyutuna göre süzgeç σ'sı: dokuma ipliklerini bastırır, motif ayrıntısını korur.

    Ölçek √(g×y): uzun kenar kullanılırsa 6:1 oranlı uzun kilimlerde kısa kenara göre fazla
    bulanıklık olur (K-019).
    """
    return float(np.clip(AUTO_SIGMA_RATIO * np.sqrt(shape[0] * shape[1]), *AUTO_SIGMA_RANGE))


def gaussian_lowpass(image: np.ndarray, cutoff: float) -> np.ndarray:
    """Frekans uzayında Gauss alçak geçiren filtre (renkli görselde kanal kanal).

    `cutoff` = f0, döngü/piksel (0 < f0 ≤ 0.5). Girdi tipinde (uint8 ise uint8) döner.
    """
    if not 0 < cutoff <= 0.5:
        raise ValueError(f"cutoff (döngü/piksel) 0-0.5 aralığında olmalı: {cutoff}")
    img = image.astype(np.float32)
    squeeze = img.ndim == 2
    if squeeze:
        img = img[..., None]
    h, w = img.shape[:2]
    pad = int(np.ceil(3 / (2 * np.pi * cutoff)))   # ~3σ yansıtmalı dolgu
    padded = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), mode="reflect")
    fy = np.fft.fftfreq(padded.shape[0])[:, None]
    fx = np.fft.rfftfreq(padded.shape[1])[None, :]
    H = np.exp(-(fx ** 2 + fy ** 2) / (2 * cutoff ** 2)).astype(np.float32)
    out = np.empty_like(img)
    for c in range(img.shape[2]):
        F = np.fft.rfft2(padded[..., c])
        out[..., c] = np.fft.irfft2(F * H, s=padded.shape[:2])[pad:pad + h, pad:pad + w]
    out = out[..., 0] if squeeze else out
    if image.dtype == np.uint8:
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)
    return out


def autocorrelation(gray: np.ndarray) -> np.ndarray:
    """Normalize edilmiş 2B otokorelasyon (Wiener–Khinchin), merkez (0 kayma) ortada, değer 1."""
    g = _gray(gray)
    g = g - g.mean()
    h, w = g.shape
    F = np.fft.rfft2(g, s=(2 * h, 2 * w))           # sıfır dolgu: döngüsel karışma yok
    ac = np.fft.irfft2(np.abs(F) ** 2, s=(2 * h, 2 * w))
    ac = np.fft.fftshift(ac)
    # Örtüşen piksel sayısına böl (yansız tahmin): büyük kaymada az örnek → gürültü
    cy, cx = h, w
    ny = (h - np.abs(np.arange(2 * h) - cy)).clip(1)[:, None]
    nx = (w - np.abs(np.arange(2 * w) - cx)).clip(1)[None, :]
    ac = ac / (ny * nx)
    return (ac / ac[cy, cx]).astype(np.float32)


def _first_peak(profile: np.ndarray, min_lag: int, max_lag: int, min_height: float) -> int | None:
    """Merkez tepe düştükten sonraki ilk belirgin yerel tepe (kayma, px)."""
    p = profile
    # merkez tepeden çık: ilk yerel minimuma kadar ilerle
    start = min_lag
    while start < max_lag - 1 and p[start + 1] < p[start]:
        start += 1
    best = None
    for i in range(max(start, 1), max_lag - 1):
        if p[i] >= p[i - 1] and p[i] >= p[i + 1] and p[i] >= min_height:
            # belirginlik: önceki minimumun en az 0.1 üstünde
            if p[i] - p[start:i + 1].min() >= 0.1:
                best = i
                break
    return best


def estimate_period(gray: np.ndarray, max_frac: float = 0.5, min_height: float = 0.2,
                    band: int = 2) -> tuple[float | None, float | None]:
    """Motif tekrar periyodu (px_x, px_y). Belirgin tepe yoksa None.

    Otokorelasyonun merkezden geçen yatay ve dikey profilleri (±`band` px içindeki en büyük değer)
    kullanılır.
    Kayma görüntü boyutunun `max_frac`'ı ile sınırlıdır (az örnekli büyük kaymalar güvenilmez).
    Parabolik ara değerleme ile alt-piksel hassasiyet.
    """
    ac = autocorrelation(gray)
    H2, W2 = ac.shape
    cy, cx = H2 // 2, W2 // 2
    prof_x = ac[cy - band:cy + band + 1, cx:].max(axis=0)   # hafif dönmeye dayanıklı: bant içi en büyük
    prof_y = ac[cy:, cx - band:cx + band + 1].max(axis=1)
    out = []
    for prof, size in ((prof_x, W2 // 2), (prof_y, H2 // 2)):
        lag = _first_peak(prof, 1, int(max_frac * size), min_height)
        if lag is None:
            out.append(None)
            continue
        l, c, r = prof[lag - 1], prof[lag], prof[lag + 1]
        den = l - 2 * c + r
        out.append(float(lag + (0.5 * (l - r) / den if den != 0 else 0.0)))
    return out[0], out[1]
