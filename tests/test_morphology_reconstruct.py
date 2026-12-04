"""Bilinen cevaplı testler: morfoloji ve yeniden oluşturma (Adım 8).

Çalıştırma: python -m tests.test_morphology_reconstruct
"""
from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np

from src.morphology import absorb_small, clean_label_map, extract_components, majority_filter, open_close
from src.reconstruct import render_label_map, to_svg


def _scene() -> np.ndarray:
    """0 zemin, 1 büyük kare (içinde 2 renkli delik), serpiştirilmiş tek piksel kırıntılar (3)."""
    L = np.zeros((200, 300), np.int32)
    L[50:150, 60:160] = 1
    L[90:110, 100:120] = 2
    rng = np.random.default_rng(0)
    ys, xs = rng.integers(0, 200, 150), rng.integers(0, 300, 150)
    L[ys, xs] = 3
    return L


def test_cleaning_keeps_partition():
    """Temizlik sonrası her piksel geçerli bir etikette; yeni etiket üretilmez."""
    L = _scene()
    for method in ("yok", "cogunluk", "acma_kapama"):
        C = clean_label_map(L, 5, method=method, min_area=10)
        assert C.shape == L.shape and set(np.unique(C)) <= set(np.unique(L)), method


def test_crumbs_absorbed_shapes_kept():
    """Tek piksel kırıntılar emilir; büyük kare ve iç delik korunur."""
    C = clean_label_map(_scene(), 5, method="cogunluk", min_area=10)
    assert (C == 3).sum() == 0
    assert abs((C == 1).sum() - (100 * 100 - 20 * 20)) < 300
    assert (C[90:110, 100:120] == 2).mean() > 0.9


def test_absorb_small_uses_surrounding_label():
    """Kırmızı alan içindeki 3×3 mavi leke kırmızıya katılır."""
    L = np.ones((50, 50), np.int32)
    L[20:23, 20:23] = 5
    assert (absorb_small(L, 20) == 1).all()


def test_majority_and_open_close_agree_on_simple_scene():
    L = _scene()
    a, b = majority_filter(L, 5), open_close(L, 5)
    assert (a == b).mean() > 0.97


def test_components():
    """Kare + iç delik: etiket 1'den bir bileşen (deliği maskede açık), etiket 2'den bir bileşen.

    Çoğunluk filtresi keskin köşeleri birkaç piksel yuvarlar: 20×20 karenin alanı ~389 olur.
    """
    C = clean_label_map(_scene(), 5, method="cogunluk", min_area=10)
    comps = {c.label: c for c in extract_components(C, 50) if c.label in (1, 2)}
    assert comps[1].bbox == (60, 50, 100, 100)
    assert comps[1].mask[45, 45] == 0 and abs(comps[2].area - 400) <= 15, comps[2].area


def test_svg_valid_and_matches_raster():
    """SVG geçerli XML; çokgenler yeniden taranınca etiket haritasının %98'inden fazlası tutar."""
    C = clean_label_map(_scene(), 5, method="cogunluk", min_area=10)
    palette = np.array([[200, 200, 200], [40, 40, 160], [160, 80, 30], [0, 0, 0]], np.uint8)
    path = Path(tempfile.mkdtemp()) / "t.svg"
    stats = to_svg(C, palette, path, epsilon=1.0)
    root = ET.parse(path).getroot()
    raster = np.zeros(C.shape, np.int32)                   # arka plan = baskın renk (0)
    for el in root.iter("{http://www.w3.org/2000/svg}path"):
        color = el.get("fill")
        lab = next(i for i, p in enumerate(palette) if "#%02x%02x%02x" % tuple(int(v) for v in p[::-1]) == color)
        rings = [np.array([[float(v) for v in pt.split()] for pt in r.strip(" MZ").split(" L")], np.int32)
                 for r in el.get("d").split("Z") if r.strip()]
        m = np.zeros(C.shape, np.uint8)
        for r in rings:                                    # evenodd: her halka XOR
            t = np.zeros(C.shape, np.uint8)
            cv2.fillPoly(t, [r], 1)
            m ^= t
        raster[m > 0] = lab
    assert stats["cokgen"] >= 2 and (raster == C).mean() > 0.98, (raster == C).mean()


def test_render():
    L = np.array([[0, 1], [1, 0]])
    pal = np.array([[0, 0, 0], [255, 255, 255]], np.uint8)
    assert render_label_map(L, pal, scale=3).shape == (6, 6, 3)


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
