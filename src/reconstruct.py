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


# Motif sınıfı renkleri (BGR): birbirinden ayırt edilebilir tonlar; metin her zaman koyu/açık zeminde
MOTIF_COLORS = [(232, 125, 37), (48, 114, 244), (148, 184, 0), (0, 166, 242), (172, 127, 238),
                (23, 138, 0), (226, 76, 106), (71, 70, 236), (0, 200, 200), (200, 160, 0),
                (60, 60, 200), (40, 160, 90), (180, 90, 200), (160, 160, 160)]


def overlay_motifs(image: np.ndarray, detections: list[dict], names: dict | None = None,
                   classes: list[str] | None = None) -> np.ndarray:
    """Tanınan motiflerin kutularını çizer ve sağa sınıf lejantı (adet ile) ekler.

    `detections`: [{"sinif", "bbox": (x, y, w, h), "guven"}]. `names`: sınıf → görünen ad.
    """
    from src.motifs import MOTIF_CLASSES

    classes = classes or MOTIF_CLASSES
    names = names or {}
    view = image.copy()
    th = max(2, int(round(max(image.shape[:2]) / 600)))
    for d in detections:
        ci = classes.index(d["sinif"]) if d["sinif"] in classes else len(classes) - 1
        x, y, w, h = d["bbox"]
        cv2.rectangle(view, (x, y), (x + w, y + h), MOTIF_COLORS[ci % len(MOTIF_COLORS)], th)
    counts: dict[str, int] = {}
    for d in detections:
        counts[d["sinif"]] = counts.get(d["sinif"], 0) + 1
    rows = sorted(counts.items(), key=lambda kv: -kv[1])
    panel_w = 260
    panel = np.full((view.shape[0], panel_w, 3), 250, np.uint8)
    cv2.putText(panel, "Bulunan motifler", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (25, 25, 25), 1, cv2.LINE_AA)
    for k, (cls, n) in enumerate(rows):
        ci = classes.index(cls) if cls in classes else len(classes) - 1
        y0 = 50 + k * 28
        cv2.rectangle(panel, (12, y0), (30, y0 + 18), MOTIF_COLORS[ci % len(MOTIF_COLORS)], -1)
        label = names.get(cls, cls)
        label = label if label.isascii() else cls      # OpenCV yazısı ASCII dışını basamaz
        cv2.putText(panel, f"{label}: {n}", (38, y0 + 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (25, 25, 25), 1, cv2.LINE_AA)
    if not rows:
        cv2.putText(panel, "(yok)", (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 1, cv2.LINE_AA)
    return np.hstack([view, panel])
