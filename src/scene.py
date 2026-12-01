"""Aşama 0: Sahne ayrıştırma (çoklu kilim).

Bir fotoğrafta birden fazla kilim varsa her birini ayrı bölge olarak bulur. Sonraki aşamalar
(perspektif A/B/C, kuantalama, motif, bilgi tabanı) her kilim için ayrı çalışır.
Tek kilim varsa akış değişmez.

Yöntem (prototip: notebooks/coklu_kilim_prototip.py, karar: docs/kararlar.md K-014):
- Doku haritası: yerel standart sapma (desenli kilim yüksek, düz duvar düşük).
- Renk sinyali: görüntü kenar şeridinden tahmin edilen zemin rengine Lab uzaklığı. Loş ışıkta düşük
  dokulu koyu bordürleri yakalamak için gerekli.
- İki sinyal ayrı ayrı Otsu ile eşiklenip birleştirilir → kapama + delik doldurma (motif
  boşlukları) → açma (saçak, etiket plakası). Çekirdek boyutları görüntü boyutuna göre ölçeklenir.
- Bağlantılı bileşenler + alan filtresi → kilim adayları (soldan sağa K1..Kn).
- Her bileşen: kontur dört kenara bölünür, her kenara doğru uydurulur, köşeler doğruların kesişimi.

Sınırlar: Birbirine değen/üst üste binen kilimler tek bileşen olur (watershed gelecek çalışma).
Yığılı kilimler ve desenli zemin desteklenmez. Kilim tüm kareyi kaplıyorsa kenar şeridi kilimin
kendisi olur; bu durumda renk sinyali kullanılmaz.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy import ndimage as ndi

from src.io_utils import resize_max_side
from src.perspective import order_corners


@dataclass
class KilimRegion:
    index: int                              # soldan sağa sıra (K1, K2, ...)
    mask: np.ndarray                        # işlenen boyutta ikili maske (uint8, 0/255)
    bbox: tuple[int, int, int, int]         # x, y, w, h (orijinal koordinat)
    corners: np.ndarray | None              # (4, 2) TL, TR, BR, BL (orijinal koordinat)


def _odd(n: float) -> int:
    n = max(3, int(round(n)))
    return n if n % 2 else n + 1


def texture_map(image: np.ndarray, kernel: int = 15) -> np.ndarray:
    """Yerel standart sapma haritası (0-255)."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mean = cv2.blur(gray, (kernel, kernel))
    std = np.sqrt(np.maximum(cv2.blur(gray * gray, (kernel, kernel)) - mean * mean, 0))
    return cv2.normalize(std, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)


def background_distance(image: np.ndarray, border: float = 0.03) -> tuple[np.ndarray, float]:
    """Her pikselin tahmini zemin rengine Lab uzaklığı (0-255) ve zemin tahmininin güveni.

    Zemin rengi görüntünün dış şeridinin medyanıdır. Güven (0-1): şeritteki renklerin ne kadar
    tekdüze olduğu. Şerit desenliyse (kilim kareyi dolduruyor) güven düşük olur.
    """
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = lab.shape[:2]
    b = max(2, int(border * min(h, w)))
    strip = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3),
                            lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    bg = np.median(strip, axis=0)
    spread = np.median(np.linalg.norm(strip - bg, axis=1))
    confidence = float(np.clip(1 - spread / 25.0, 0, 1))
    dist = np.linalg.norm(lab - bg, axis=2)
    return cv2.normalize(dist, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8), confidence


def foreground_mask(image: np.ndarray) -> np.ndarray:
    """Doku ve renk sinyallerinden temizlenmiş kilim maskesi (0/255)."""
    side = max(image.shape[:2])
    tex = texture_map(image, _odd(side / 130))
    _, mask = cv2.threshold(tex, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dist, conf = background_distance(image)
    if conf > 0.4:
        _, color = cv2.threshold(dist, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        mask = cv2.bitwise_or(mask, color)
    se = cv2.getStructuringElement(cv2.MORPH_RECT, (_odd(side / 45),) * 2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, se)            # motif boşluklarını kapat
    mask = (ndi.binary_fill_holes(mask > 0) * 255).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, se)             # saçak ve etiketleri sil
    return mask


def corners_from_contour(contour: np.ndarray) -> np.ndarray:
    """Konturun dört kenarına doğru uydurup kesişimlerden köşeleri hesaplar (TL, TR, BR, BL).

    Kenarlar `minAreaRect` kutusuna göre ayrılır; her kenarın orta %80'indeki kontur noktalarına
    Huber doğrusu uydurulur. Yeterli nokta yoksa kutunun köşeleri döner.
    """
    box = cv2.boxPoints(cv2.minAreaRect(contour))
    pts = contour.reshape(-1, 2).astype(np.float32)
    lines = []
    for i in range(4):
        a, b = box[i], box[(i + 1) % 4]
        d = b - a
        length = float(np.linalg.norm(d))
        if length < 1:
            return order_corners(box)
        nrm = np.array([-d[1], d[0]]) / length
        dist = np.abs((pts - a) @ nrm)
        t = ((pts - a) @ d) / (d @ d)
        sel = pts[(dist < 0.04 * length + 8) & (t > 0.1) & (t < 0.9)]
        if len(sel) < 10:
            return order_corners(box)
        vx, vy, x0, y0 = cv2.fitLine(sel, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        lines.append((np.array([x0, y0]), np.array([vx, vy])))
    corners = []
    for i in range(4):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        try:
            s = np.linalg.solve(np.array([d1, -d2]).T, p2 - p1)
        except np.linalg.LinAlgError:
            return order_corners(box)
        corners.append(p1 + s[0] * d1)
    quad = order_corners(np.array(corners))
    # Tutarlılık: dışbükey olmalı ve alanı konturun alanına yakın olmalı (aksi hâlde kenar
    # doğrularından biri saçak/gölgeye kaymıştır; güvenli yedek kutudur).
    area_ratio = cv2.contourArea(quad) / max(cv2.contourArea(contour), 1.0)
    if not cv2.isContourConvex(quad.astype(np.float32)) or not 0.85 < area_ratio < 1.2:
        return order_corners(box)
    return quad


def find_kilims(image: np.ndarray, min_area_ratio: float = 0.02,
                max_side: int = 1000) -> list[KilimRegion]:
    """Fotoğraftaki kilim bölgelerini bulur, soldan sağa sıralı döndürür.

    İşlem `max_side` boyutuna küçültülmüş görüntüde yapılır; bbox ve köşeler orijinal koordinattadır.
    """
    small, scale = resize_max_side(image, max_side)
    mask = foreground_mask(small)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    h, w = mask.shape
    regions = []
    for i in sorted(range(1, n), key=lambda i: stats[i][0]):
        x, y, bw, bh, area = stats[i]
        if area < min_area_ratio * h * w:
            continue
        comp = ((labels == i) * 255).astype(np.uint8)
        contours, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        corners = corners_from_contour(max(contours, key=cv2.contourArea)) / scale
        regions.append(KilimRegion(index=len(regions) + 1, mask=comp,
                                   bbox=tuple(int(round(v / scale)) for v in (x, y, bw, bh)),
                                   corners=corners.astype(np.float32)))
    return regions
