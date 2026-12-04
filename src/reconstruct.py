"""Aşama 7: Dijital yeniden oluşturma (kararlar K-019).

Temizlenmiş palet haritasından kilimin temiz dijital deseni yeniden çizilir.

Çıktılar:
- Palet renkleriyle boyanmış keskin PNG (büyütmede en yakın komşu: renkler karışmaz).
- SVG: her renk bölgesi dış kontur + delikleriyle (`RETR_CCOMP`) `approxPolyDP` ile çokgene çevrilir,
  `fill-rule="evenodd"` ile delikler korunur. Çokgen basitleştirmesinden doğan ince boşluklar
  görünmesin diye en baskın renk arka plan dikdörtgeni olarak çizilir.
- Motif etiketlerinin bindirildiği görsel ve lejant (Adım 9).
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def _hex(bgr) -> str:
    b, g, r = (int(v) for v in bgr)
    return f"#{r:02x}{g:02x}{b:02x}"


def render_label_map(labels: np.ndarray, palette_bgr: np.ndarray, scale: int = 1) -> np.ndarray:
    """Etiket haritasını palet renkleriyle boyar. Büyütmede en yakın komşu kullanılır."""
    img = palette_bgr[labels]
    if scale != 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    return img


def to_svg(labels: np.ndarray, palette_bgr: np.ndarray, path: Path, epsilon: float = 1.5,
           min_area: float = 0) -> dict:
    """Her renk bölgesini çokgene çevirip SVG olarak yazar. Dönüş: {çokgen, nokta, bayt}."""
    h, w = labels.shape
    counts = np.bincount(labels.ravel(), minlength=len(palette_bgr))
    base = int(np.argmax(counts))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
             f'<rect width="{w}" height="{h}" fill="{_hex(palette_bgr[base])}"/>']
    n_poly = n_pts = 0
    for c in np.argsort(-counts):          # büyük alanlı renkler önce
        if c == base or counts[c] == 0:
            continue
        mask = (labels == c).astype(np.uint8)
        contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        if hier is None:
            continue
        hier = hier[0]
        d = []
        for i, cnt in enumerate(contours):
            if hier[i][3] != -1:            # delikler kendi dış konturuyla birlikte yazılır
                continue
            if cv2.contourArea(cnt) < min_area:
                continue
            rings = [cnt]
            child = hier[i][2]
            while child != -1:
                rings.append(contours[child])
                child = hier[child][0]
            for ring in rings:
                poly = cv2.approxPolyDP(ring, epsilon, True).reshape(-1, 2)
                if len(poly) < 3:
                    continue
                d.append("M" + " L".join(f"{x} {y}" for x, y in poly) + " Z")
                n_pts += len(poly)
            n_poly += 1
        if d:
            parts.append(f'<path fill="{_hex(palette_bgr[c])}" fill-rule="evenodd" d="{" ".join(d)}"/>')
    parts.append("</svg>")
    text = "\n".join(parts)
    Path(path).write_text(text, encoding="utf-8")
    return {"cokgen": n_poly, "nokta": n_pts, "bayt": len(text.encode("utf-8"))}


def overlay_motifs(image: np.ndarray, detections: list[dict]) -> np.ndarray:
    """Tanınan motiflerin kutularını ve sınıf adlarını görselin üzerine çizer."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")
