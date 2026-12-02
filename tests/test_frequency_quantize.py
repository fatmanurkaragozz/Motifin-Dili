"""Bilinen cevaplı testler: frekans ve kuantalama (Adım 7).

Çalıştırma: python -m tests.test_frequency_quantize   (pytest kuruluysa: pytest tests)
"""
from __future__ import annotations

import cv2
import numpy as np

from src.frequency import estimate_period, gaussian_lowpass, sigma_to_cutoff
from src.quantize import merge_similar_clusters, quantize


def test_period_random_tile():
    """37×23 px rastgele karo + gürültü → periyot (37, 23)."""
    rng = np.random.default_rng(0)
    tile = (rng.random((23, 37)) * 255).astype(np.float32)
    img = np.tile(tile, (20, 15))[:400, :500] + rng.normal(0, 20, (400, 500))
    px, py = estimate_period(img)
    assert abs(px - 37) < 0.5 and abs(py - 23) < 0.5, (px, py)


def test_period_rotated_pattern():
    """64×48 px desen 2° döndürülmüş → yaklaşık (64, 48)."""
    yy, xx = np.mgrid[0:600, 0:800]
    pat = ((np.sin(2 * np.pi * xx / 64) > 0.3) | (np.sin(2 * np.pi * yy / 48) > 0.5)).astype(np.float32) * 200
    rot = cv2.warpAffine(pat, cv2.getRotationMatrix2D((400, 300), 2, 1), (800, 600),
                         borderMode=cv2.BORDER_REFLECT)
    px, py = estimate_period(rot)
    assert abs(px - 64) < 1 and abs(py - 48) < 1, (px, py)


def test_period_noise_has_none():
    """Saf gürültüde tekrar yok → (None, None)."""
    assert estimate_period(np.random.default_rng(1).normal(0, 30, (400, 500))) == (None, None)


def test_lowpass_equals_spatial_gaussian():
    """Konvolüsyon teoremi: frekans uzayı Gauss = uzamsal Gauss (σ = 1 / (2π f0))."""
    x = (np.random.default_rng(2).random((300, 420, 3)) * 255).astype(np.float32)
    for sigma in (1.0, 2.5):
        a = gaussian_lowpass(x, sigma_to_cutoff(sigma))
        b = cv2.GaussianBlur(x, (0, 0), sigma, borderType=cv2.BORDER_REFLECT_101)
        assert np.abs(a - b)[10:-10, 10:-10].mean() < 0.1


def test_quantize_recovers_known_palette():
    """4 renkli yapay kilim + hafif gürültü: elle K=4 paleti ±3 içinde bulur."""
    colors = np.array([[40, 40, 160], [200, 220, 230], [60, 30, 20], [30, 140, 40]], np.uint8)
    rng = np.random.default_rng(3)
    lab = rng.integers(0, 4, (60, 80)).repeat(5, 0).repeat(5, 1)
    img = np.clip(colors[lab].astype(np.int16) + rng.integers(-3, 4, (300, 400, 3)), 0, 255).astype(np.uint8)
    q = quantize(img, k=4, diagnostics=False)
    found = sorted(map(tuple, q.palette_bgr.astype(int)))
    expect = sorted(map(tuple, colors.astype(int)))
    assert all(np.abs(np.array(f) - np.array(e)).max() <= 3 for f, e in zip(found, expect)), found


def test_merge_joins_shades_keeps_hues():
    """Aynı kırmızının iki tonu birleşir, mavi ayrı kalır."""
    img = np.zeros((100, 300, 3), np.uint8)
    img[:, :100] = (40, 40, 170)     # kırmızı
    img[:, 100:200] = (44, 44, 180)  # biraz açık kırmızı
    img[:, 200:] = (170, 80, 30)     # mavi
    q = quantize(img, k=3, diagnostics=False)
    merged = merge_similar_clusters(q, 8.0)
    assert merged.k == 2, merged.k


if __name__ == "__main__":
    import sys
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"geçti  {t.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"KALDI  {t.__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} test geçti")
    sys.exit(1 if failed else 0)
