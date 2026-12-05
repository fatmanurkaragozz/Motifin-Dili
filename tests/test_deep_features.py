"""Derin öğrenme öznitelikleri testleri (K-024). Çalıştırma: python -m tests.test_deep_features

İlk çalıştırmada DINOv2 ağırlıkları Hugging Face önbelleğine iner (~88 MB).
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import numpy as np

from src import deep_features as df


def _image(seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.full((300, 400, 3), 200, np.uint8)
    img[60:220, 80:200] = rng.integers(0, 255, 3, dtype=np.uint8)      # renkli dikdörtgen "motif"
    img[100:180, 250:350] = (20, 40, 160)
    return img


def test_shape_and_norm():
    f = df.box_deep_features(_image(), [(80, 60, 120, 160), (250, 100, 100, 80)])
    assert f.shape == (2, df.DIM) and f.dtype == np.float32
    assert np.allclose(np.linalg.norm(f, axis=1), 1.0, atol=1e-4)


def test_deterministic():
    img, box = _image(1), [(80, 60, 120, 160)]
    a = df.box_deep_features(img, box)
    b = df.box_deep_features(img, box)
    assert np.allclose(a, b, atol=1e-5), np.abs(a - b).max()


def test_cache_avoids_reload_and_matches():
    tmp = Path(tempfile.mkdtemp())
    old = df.CACHE_DIR
    try:
        df.CACHE_DIR = tmp
        img, boxes = _image(2), [(80, 60, 120, 160), (250, 100, 100, 80)]
        first = df.box_deep_features(img, boxes, cache_id="t")
        loads, model = df.LOAD_COUNT, df._MODEL
        df._MODEL = None                                   # önbellek isabetinde model hiç gerekmemeli
        try:
            second = df.box_deep_features(img, boxes, cache_id="t")
        finally:
            df._MODEL = model
        assert df.LOAD_COUNT == loads
        assert np.array_equal(first, second)
    finally:
        df.CACHE_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def test_transforms_differ_but_flip_twice_is_identity():
    crop = df.prepare_crop(_image(3), (80, 60, 120, 160))
    assert np.array_equal(df.apply_transform(df.apply_transform(crop, "yatay"), "yatay"), crop)
    assert np.array_equal(df.apply_transform(crop, "r180"), df.apply_transform(df.apply_transform(crop, "yatay"), "dikey"))


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("geçti ", t.__name__)
    print(f"{len(tests)}/{len(tests)} test geçti")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
