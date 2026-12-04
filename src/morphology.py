"""Aşama 4: Morfolojik işlemler (kararlar K-019).

Kuantalanmış etiket haritasındaki motif bölgeleri temizlenir ve birbirinden ayrılır. Harita bir
bölümlemedir (her piksel tam bir renge ait); temizlik sonrası da öyle kalır.

Yöntem:
- Çoğunluk (mod) filtresi: her renk maskesine k×k kutu süzgeci uygulanır, her piksel komşuluğunda
  en sık görülen renge atanır. Bölümlemeyi bozmadan kırıntıları ve tırtıklı kenarları düzeltir.
- Alternatif: renk başına açma (kırıntı sil) + kapama (boşluk doldur) ile elipsel çekirdek; işlem
  sonrası sahipsiz ya da çakışan pikseller çoğunluk rengine verilir.
- Kırıntı emme: alanı `min_area`'dan küçük bağlantılı bileşenler silinmez, çevresindeki (1 px
  halka) en yaygın renge katılır. Böylece delik ya da boş piksel oluşmaz.
- Bileşenler: her renk için 8-bağlantılı `connectedComponentsWithStats`; kutu, alan, merkez ve
  kutu içi maske (delikleri korunur; motif tanıma gerekirse doldurur).
- Çekirdek ve alan eşiği görüntü boyutuna göre ölçeklenir (`auto_params`).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

KERNEL_RATIO = 0.004      # çekirdek ≈ √(g×y) × oran (2000² → 9, 1000² → 5)
MIN_AREA_RATIO = 0.004    # kırıntı eşiği ≈ (√(g×y) × oran)² (2000² → 64 px²)


@dataclass
class Component:
    label: int                          # palet indeksi (renk)
    bbox: tuple[int, int, int, int]     # x, y, w, h
    area: int
    centroid: tuple[float, float]
    mask: np.ndarray                    # bbox içindeki ikili maske (uint8 0/1)


def _odd(n: float) -> int:
    n = max(3, int(round(n)))
    return n if n % 2 else n + 1


def auto_params(shape: tuple[int, ...]) -> tuple[int, int]:
    """(çekirdek boyutu, en küçük bileşen alanı) — ölçek √(g×y) (uzun kilimde aşırı büyümesin)."""
    side = float(np.sqrt(shape[0] * shape[1]))
    return _odd(KERNEL_RATIO * side), max(4, int(round((MIN_AREA_RATIO * side) ** 2)))


def color_masks(labels: np.ndarray) -> dict[int, np.ndarray]:
    """Her palet rengi için ikili maske (uint8 0/1)."""
    return {int(c): (labels == c).astype(np.uint8) for c in np.unique(labels)}


def majority_filter(labels: np.ndarray, kernel_size: int, iterations: int = 1) -> np.ndarray:
    """Çoğunluk (mod) filtresi: k×k komşulukta en sık etiket. Eşitlikte mevcut etiket korunur."""
    out = labels.copy()
    n = int(labels.max()) + 1
    for _ in range(iterations):
        votes = np.empty((n,) + labels.shape, np.float32)
        for c in range(n):
            votes[c] = cv2.boxFilter((out == c).astype(np.float32), -1, (kernel_size, kernel_size),
                                     normalize=False, borderType=cv2.BORDER_REFLECT)
        # mevcut etikete küçük öncelik: eşitlikte değişmesin
        votes[out, np.arange(out.shape[0])[:, None], np.arange(out.shape[1])[None, :]] += 0.5
        out = np.argmax(votes, axis=0).astype(labels.dtype)
    return out


def open_close(labels: np.ndarray, kernel_size: int) -> np.ndarray:
    """Renk başına açma + kapama.

    Çakışma kuralı: pikselin özgün rengi işlenmiş maskesinde hâlâ varsa korunur; yoksa onu
    sahiplenen (ilk) renk alır; hiçbir renk sahiplenmiyorsa çoğunluk filtresiyle doldurulur.
    """
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    n = int(labels.max()) + 1
    processed = np.zeros((n,) + labels.shape, np.uint8)
    for c in range(n):
        m = (labels == c).astype(np.uint8)
        if m.any():
            processed[c] = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, se), cv2.MORPH_CLOSE, se)
    ii, jj = np.indices(labels.shape)
    own = processed[labels, ii, jj] > 0
    claims = processed.sum(axis=0)
    result = np.where(own, labels, np.argmax(processed, axis=0)).astype(labels.dtype)
    holes = claims == 0
    if holes.any():
        filled = majority_filter(np.where(holes, labels, result).astype(labels.dtype), kernel_size)
        result[holes] = filled[holes]
    return result


def absorb_small(labels: np.ndarray, min_area: int, max_rounds: int = 3) -> np.ndarray:
    """Alanı `min_area`'dan küçük bileşenleri çevrelerindeki en yaygın renge katar."""
    out = labels.copy()
    kernel = np.ones((3, 3), np.uint8)
    for _ in range(max_rounds):
        changed = 0
        for c in np.unique(out):
            n, cc, stats, _ = cv2.connectedComponentsWithStats((out == c).astype(np.uint8), connectivity=8)
            small = np.where(stats[1:, cv2.CC_STAT_AREA] < min_area)[0] + 1
            for i in small:
                x, y, w, h = stats[i, :4]
                x0, y0 = max(x - 1, 0), max(y - 1, 0)
                x1, y1 = min(x + w + 1, out.shape[1]), min(y + h + 1, out.shape[0])
                local = (cc[y0:y1, x0:x1] == i).astype(np.uint8)
                ring = (cv2.dilate(local, kernel) > 0) & (local == 0)
                neigh = out[y0:y1, x0:x1][ring]
                neigh = neigh[neigh != c]
                if neigh.size == 0:
                    continue
                vals, counts = np.unique(neigh, return_counts=True)
                out[y0:y1, x0:x1][local > 0] = vals[np.argmax(counts)]
                changed += 1
        if changed == 0:
            break
    return out


def clean_label_map(labels: np.ndarray, kernel_size: int | None = None,
                    method: str = "cogunluk", min_area: int | None = None) -> np.ndarray:
    """Etiket haritasını temizler: çoğunluk filtresi ya da açma/kapama, ardından kırıntı emme.

    `method`: "cogunluk", "acma_kapama" ya da "yok" (yalnız kırıntı emme).
    `kernel_size` / `min_area` verilmezse görüntü boyutundan hesaplanır.
    """
    auto_k, auto_a = auto_params(labels.shape)
    k = kernel_size or auto_k
    a = auto_a if min_area is None else min_area
    if method == "cogunluk":
        out = majority_filter(labels, k)
    elif method == "acma_kapama":
        out = open_close(labels, k)
    elif method == "yok":
        out = labels.copy()
    else:
        raise ValueError(f"bilinmeyen yöntem: {method}")
    return absorb_small(out, a) if a > 1 else out


def extract_components(labels: np.ndarray, min_area: int) -> list[Component]:
    """Bağlantılı bileşen analizi (8-bağlantı). `min_area`'dan küçük bileşenler atılır."""
    comps: list[Component] = []
    for c in np.unique(labels):
        n, cc, stats, cents = cv2.connectedComponentsWithStats((labels == c).astype(np.uint8),
                                                               connectivity=8)
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if area < min_area:
                continue
            x, y, w, h = (int(v) for v in stats[i, :4])
            comps.append(Component(label=int(c), bbox=(x, y, w, h), area=area,
                                   centroid=(float(cents[i][0]), float(cents[i][1])),
                                   mask=(cc[y:y + h, x:x + w] == i).astype(np.uint8)))
    return comps
