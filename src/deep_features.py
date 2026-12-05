"""Derin öğrenme öznitelikleri (karşılaştırma amaçlı; kararlar K-024).

Hazır eğitilmiş DINOv2 ViT-S/14 ağından motif kesitleri için öznitelik vektörü çıkarılır. Ağ eğitilmez
(yalnız ileri geçiş). Amaç, klasik öznitelikler (Hu, HOG, Fourier…) ile aynı k-NN ve aynı gruplu çapraz
doğrulama altında karşılaştırma yapmaktır. İşlem hattının varsayılanı klasik özniteliklerdir.

- Model: `timm/vit_small_patch14_dinov2.lvd142m` (Apache-2.0). `timm` yalnız ağırlık dosyası indirir;
  uzak depodan kod çalıştırmaz.
- Girdi: kesit %10 kenar payıyla alınır, en-boy oranı korunarak 224×224'e sığdırılır (boşluk ortalama renk),
  ImageNet ortalama/std ile normalize edilir.
- Çıktı: CLS vektörü (384 boyut), L2 normlu.
- Önbellek: `outputs/cache/dinov2/<görsel_id>.npz` içinde kutu → vektör; aynı kutu yeniden hesaplanmaz.
- Cihaz: Mac grafik işlemcisi (MPS) varsa o, yoksa 3 çekirdekli CPU.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from src.config import OUTPUTS_DIR

MODEL_NAME = "vit_small_patch14_dinov2.lvd142m"
INPUT_SIZE = 224
DIM = 384
CACHE_DIR = OUTPUTS_DIR / "cache" / "dinov2"
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)
_MODEL = None
_DEVICE = None
LOAD_COUNT = 0          # testler için: model kaç kez yüklendi


def _load():
    """Modeli bir kez yükler (ilk çağrıda ağırlıklar Hugging Face önbelleğine iner)."""
    global _MODEL, _DEVICE, LOAD_COUNT
    if _MODEL is None:
        import timm
        import torch
        torch.set_num_threads(3)
        _DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
        _MODEL = timm.create_model(MODEL_NAME, pretrained=True, num_classes=0, img_size=INPUT_SIZE)
        _MODEL.eval().to(_DEVICE)
        LOAD_COUNT += 1
    return _MODEL, _DEVICE


def prepare_crop(image_bgr: np.ndarray, bbox, margin: float = 0.10) -> np.ndarray:
    """Kesiti alır, kare tuvale en-boy oranını koruyarak yerleştirir. Dönüş: 224×224×3 RGB float32 (normalize)."""
    H, W = image_bgr.shape[:2]
    x, y, w, h = (int(v) for v in bbox)
    m = int(round(margin * max(w, h)))
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    crop = cv2.cvtColor(image_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
    if crop.size == 0:
        crop = np.zeros((1, 1, 3), np.uint8)
    s = INPUT_SIZE / max(crop.shape[:2])
    nw, nh = max(1, int(round(crop.shape[1] * s))), max(1, int(round(crop.shape[0] * s)))
    crop = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    canvas = np.empty((INPUT_SIZE, INPUT_SIZE, 3), np.uint8)
    canvas[:] = crop.reshape(-1, 3).mean(axis=0).astype(np.uint8)
    oy, ox = (INPUT_SIZE - nh) // 2, (INPUT_SIZE - nw) // 2
    canvas[oy:oy + nh, ox:ox + nw] = crop
    return ((canvas.astype(np.float32) / 255.0) - _MEAN) / _STD


def extract(crops: list[np.ndarray], batch: int = 32) -> np.ndarray:
    """Hazırlanmış kesitlerden (prepare_crop çıktısı) L2 normlu öznitelik matrisi (n × 384)."""
    if not crops:
        return np.zeros((0, DIM), np.float32)
    import torch
    model, device = _load()
    out = []
    with torch.inference_mode():
        for i in range(0, len(crops), batch):
            x = torch.from_numpy(np.stack(crops[i:i + batch]).transpose(0, 3, 1, 2)).to(device)
            out.append(model(x).float().cpu().numpy())
    f = np.concatenate(out).astype(np.float32)
    return f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-12)


TRANSFORMS = ("", "yatay", "dikey", "r180")      # "" = özgün; çoğaltma yalnız eğitim katında kullanılır


def apply_transform(arr: np.ndarray, t: str) -> np.ndarray:
    """Görüntü/etiket dizisine aynalama ya da 180° döndürme uygular (kopya döner)."""
    if t == "":
        return arr
    if t == "yatay":
        return np.ascontiguousarray(arr[:, ::-1])
    if t == "dikey":
        return np.ascontiguousarray(arr[::-1])
    if t == "r180":
        return np.ascontiguousarray(arr[::-1, ::-1])
    raise ValueError(t)


def _key(bbox, transform: str = "") -> str:
    return ",".join(str(int(v)) for v in bbox) + (f"|{transform}" if transform else "")


def box_deep_features(image_bgr: np.ndarray, bboxes: list, cache_id: str | None = None,
                      transform: str = "") -> np.ndarray:
    """Bir görseldeki kutular için öznitelikler; `cache_id` verilirse önbellek kullanılır.

    `transform`: kesite uygulanacak aynalama/döndürme (bkz. TRANSFORMS).
    """
    cache: dict[str, np.ndarray] = {}
    path = CACHE_DIR / f"{cache_id}.npz" if cache_id else None
    if path and path.exists():
        with np.load(path) as z:
            cache = {k: z[k] for k in z.files}
    missing = [b for b in bboxes if _key(b, transform) not in cache]
    if missing:
        feats = extract([apply_transform(prepare_crop(image_bgr, b), transform) for b in missing])
        for b, f in zip(missing, feats):
            cache[_key(b, transform)] = f
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, **cache)
    if not bboxes:
        return np.zeros((0, DIM), np.float32)
    return np.stack([cache[_key(b, transform)] for b in bboxes])
