"""Aşama 2: Renk kuantalama (kararlar K-018).

K-means ile renk sayısı azaltılır ve kilimin palet haritası çıkarılır.

Yöntem:
- Algısal olarak daha düzgün olduğu için float Lab uzayında çalışılır (L 0-100, a/b ≈ -128..127).
- K-means ~30k piksellik rastgele örnekle eğitilir (sabit tohum), tüm piksellere uygulanır.
- Otomatik K: önce bilerek fazla küme (K=`k_max`, 12) ile bölünür, sonra birbirine CIEDE2000 farkı
  `delta_e` (8) altında kalan renkler birleştirilir. Böylece aynı rengin ışık/gölge tonları
  birleşir, küçük alanlı vurgu renkleri (mavi, yeşil, sarı) korunur. Sonuçtaki K, algısal olarak
  ayırt edilen renk sayısıdır.
- Tanı amaçlı dirsek (inertia, kneedle) ve silhouette (5k örnek) de hesaplanır. Bunlar kilimlerde
  K=3-5 veriyor ve vurgu renklerini kaybettiriyor (K-018); seçimde kullanılmaz, raporlanır.
- `k` elle verilirse tam o kadar renk kullanılır, birleştirme yapılmaz.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

DEFAULT_MERGE_DE = 8.0   # CIEDE2000; altı aynı rengin ışık/gölge tonu sayılır (K-018)


@dataclass
class QuantizationResult:
    labels: np.ndarray          # (H, W) int, her pikselin palet indeksi
    palette_bgr: np.ndarray     # (K, 3) uint8
    quantized: np.ndarray       # (H, W, 3) paletle boyanmış görsel
    k: int
    scores: dict = field(default_factory=dict)  # K → {"inertia", "silhouette"}
    palette_lab: np.ndarray | None = None       # (K, 3) float Lab
    counts: np.ndarray | None = None            # (K,) piksel sayısı
    info: dict = field(default_factory=dict)    # seçim gerekçesi, birleştirmeler


def to_lab_float(image_bgr: np.ndarray) -> np.ndarray:
    """BGR uint8 → float32 Lab (L: 0-100, a/b: yaklaşık -128..127)."""
    return cv2.cvtColor(image_bgr.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def lab_to_bgr(lab: np.ndarray) -> np.ndarray:
    """float Lab (N, 3) → BGR uint8 (N, 3)."""
    bgr = cv2.cvtColor(lab.reshape(-1, 1, 3).astype(np.float32), cv2.COLOR_LAB2BGR)
    return np.clip(np.rint(bgr.reshape(-1, 3) * 255), 0, 255).astype(np.uint8)


def _sample(pixels: np.ndarray, n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if len(pixels) <= n:
        return pixels
    return pixels[rng.choice(len(pixels), n, replace=False)]


def _elbow(ks: list[int], inertia: list[float]) -> int:
    """Kneedle: normalize inertia eğrisinde uç noktaları birleştiren doğruya en uzak K."""
    x = (np.array(ks, float) - ks[0]) / (ks[-1] - ks[0])
    y = np.array(inertia, float)
    y = (y - y.min()) / max(y.max() - y.min(), 1e-12)
    # doğru: (0, 1) → (1, 0); uzaklık ∝ 1 - x - y
    return ks[int(np.argmax(1 - x - y))]


def choose_k(lab_pixels: np.ndarray, k_min: int, k_max: int,
             sample: int, seed: int, sil_sample: int = 5000) -> tuple[int, dict]:
    """Dirsek + silhouette ile K seçer. (seçilen K, skor tablosu) döndürür.

    Skor tablosu: {K: {"inertia", "silhouette"}, "_dirsek": K, "_silhouette_en_iyi": K}.
    """
    fit = _sample(lab_pixels, sample, seed)
    sil = _sample(fit, sil_sample, seed + 1)
    scores: dict = {}
    for k in range(k_min, k_max + 1):
        km = KMeans(n_clusters=k, n_init=3, random_state=seed).fit(fit)
        s = silhouette_score(sil, km.predict(sil)) if k > 1 else 0.0
        scores[k] = {"inertia": float(km.inertia_), "silhouette": float(s)}
    ks = list(range(k_min, k_max + 1))
    elbow = _elbow(ks, [scores[k]["inertia"] for k in ks])
    best_sil = max(scores[k]["silhouette"] for k in ks)
    ok = [k for k in ks if scores[k]["silhouette"] >= 0.9 * best_sil]
    chosen = min(ok, key=lambda k: (abs(k - elbow), -k))
    scores["_dirsek"] = elbow
    scores["_silhouette_en_iyi"] = max(ks, key=lambda k: scores[k]["silhouette"])
    return chosen, scores


def _result_from(lab: np.ndarray, centers: np.ndarray, shape: tuple[int, int], k: int,
                 scores: dict, info: dict) -> QuantizationResult:
    labels = _assign(lab, centers).reshape(shape)
    counts = np.bincount(labels.ravel(), minlength=len(centers))
    palette = lab_to_bgr(centers)
    return QuantizationResult(labels=labels, palette_bgr=palette, quantized=palette[labels], k=k,
                              scores=scores, palette_lab=centers.astype(np.float32),
                              counts=counts, info=info)


def _assign(lab: np.ndarray, centers: np.ndarray, chunk: int = 500_000) -> np.ndarray:
    """Her pikseli en yakın merkeze (Öklid, Lab) atar; bellek için parça parça."""
    out = np.empty(len(lab), np.int32)
    c2 = (centers ** 2).sum(axis=1)
    for i in range(0, len(lab), chunk):
        x = lab[i:i + chunk]
        d = c2[None, :] - 2 * x @ centers.T
        out[i:i + chunk] = np.argmin(d, axis=1)
    return out


def quantize(image_bgr: np.ndarray, k: int | None = None, seed: int = 42, k_min: int = 3,
             k_max: int = 12, sample: int = 30_000, sil_sample: int = 5000,
             merge_de: float | None = DEFAULT_MERGE_DE, diagnostics: bool = True
             ) -> QuantizationResult:
    """Görseli K renge indirger.

    `k=None`: K=`k_max` ile aşırı bölme + CIEDE2000 < `merge_de` birleştirme (otomatik K).
    `diagnostics`: dirsek ve silhouette skorlarını da hesaplar (yalnızca rapor için).
    `k` verilirse tam o kadar renk; birleştirme yapılmaz.
    """
    h, w = image_bgr.shape[:2]
    lab = to_lab_float(image_bgr).reshape(-1, 3)
    info: dict = {}
    scores: dict = {}
    if k is None:
        k_fit = k_max
        info["secim"] = f"aşırı bölme K={k_max} + CIEDE2000<{merge_de} birleştirme"
        if diagnostics:
            _, scores = choose_k(lab, k_min, k_max, sample, seed, sil_sample)
            info["tani"] = {"dirsek": scores["_dirsek"], "silhouette_en_iyi": scores["_silhouette_en_iyi"]}
    else:
        k_fit, merge_de = k, None
        info["secim"] = f"elle K={k}"
    km = KMeans(n_clusters=k_fit, n_init=5, random_state=seed).fit(_sample(lab, sample, seed))
    result = _result_from(lab, km.cluster_centers_, (h, w), k_fit, scores, info)
    if merge_de:
        result = merge_similar_clusters(result, merge_de)
    return result


def merge_similar_clusters(result: QuantizationResult, delta_e: float) -> QuantizationResult:
    """Lab'da birbirine CIEDE2000 farkı `delta_e`'den küçük palet renklerini birleştirir.

    En yakın çift önce birleştirilir; yeni merkez piksel sayısıyla ağırlıklı ortalamadır. Hiçbir
    çift eşiğin altında kalmayana kadar tekrar edilir.
    """
    centers = result.palette_lab.astype(np.float64).copy()
    counts = result.counts.astype(np.float64).copy()
    groups = [[i] for i in range(len(centers))]
    merges = []
    while len(centers) > 1:
        n = len(centers)
        a, b = np.triu_indices(n, 1)
        de = deltaE_ciede2000(centers[a], centers[b])
        j = int(np.argmin(de))
        if de[j] >= delta_e:
            break
        i1, i2 = int(a[j]), int(b[j])
        merges.append(round(float(de[j]), 2))
        tot = counts[i1] + counts[i2]
        centers[i1] = (centers[i1] * counts[i1] + centers[i2] * counts[i2]) / max(tot, 1)
        counts[i1] = tot
        groups[i1] += groups[i2]
        centers, counts = np.delete(centers, i2, 0), np.delete(counts, i2)
        del groups[i2]
    old_to_new = np.empty(len(result.palette_lab), np.int32)
    for new, members in enumerate(groups):
        old_to_new[members] = new
    labels = old_to_new[result.labels]
    palette = lab_to_bgr(centers)
    info = {**result.info, "birlesen_cift_dE": merges, "birlestirme_esigi": delta_e,
            "k_birlestirme_oncesi": result.k}
    return QuantizationResult(labels=labels, palette_bgr=palette, quantized=palette[labels],
                              k=len(centers), scores=result.scores,
                              palette_lab=centers.astype(np.float32),
                              counts=np.bincount(labels.ravel(), minlength=len(centers)), info=info)


def palette_strip(result: QuantizationResult, height: int = 60, width: int = 600) -> np.ndarray:
    """Paleti piksel oranlarıyla orantılı genişlikte şerit olarak çizer (çoktan aza)."""
    order = np.argsort(-result.counts)
    frac = result.counts[order] / result.counts.sum()
    strip = np.zeros((height, width, 3), np.uint8)
    x = 0
    for idx, f in zip(order, frac):
        x2 = width if idx == order[-1] else x + max(1, int(round(f * width)))
        strip[:, x:x2] = result.palette_bgr[idx]
        x = x2
    return strip
