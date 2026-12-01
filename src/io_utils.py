"""Ortak giriş/çıkış yardımcıları (görsel okuma-yazma, CSV, JSON, çıktı klasörleri)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from src.config import CANDIDATES_DIR, OUTPUTS_DIR


def read_image(path: str | Path) -> np.ndarray:
    """Görseli BGR olarak okur.

    `cv2.imread` Türkçe karakterli yollarda sorun çıkarabildiği için
    dosya önce bayt olarak okunup `cv2.imdecode` ile çözülür.
    """
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Görsel okunamadı: {path}")
    return image


def write_image(path: str | Path, image: np.ndarray) -> None:
    """Görseli uzantısına göre kodlayıp yazar (Türkçe karakterli yollar için güvenli)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(path.suffix or ".png", image)
    if not ok:
        raise ValueError(f"Görsel kodlanamadı: {path}")
    buf.tofile(str(path))


def resize_max_side(image: np.ndarray, max_side: int) -> tuple[np.ndarray, float]:
    """Uzun kenarı `max_side`'ı aşan görseli küçültür. (görsel, ölçek) döndürür."""
    h, w = image.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale == 1.0:
        return image, 1.0
    size = (round(w * scale), round(h * scale))
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA), scale


def output_dir(image_id: str) -> Path:
    """`outputs/<gorsel_id>/` klasörünü oluşturup döndürür."""
    out = OUTPUTS_DIR / image_id
    out.mkdir(parents=True, exist_ok=True)
    return out


def save_json(path: str | Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read_csv_rows(path: str | Path) -> list[dict]:
    """CSV'yi sözlük listesi olarak okur. `utf-8-sig` hem BOM'lu hem BOM'suz dosyayı açar."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def read_commons_candidates() -> dict[str, dict]:
    """Tüm Commons aday listelerini (`candidates_commons*.csv`: temel + ortam) pageid → satır olarak birleştirir."""
    merged: dict[str, dict] = {}
    for path in sorted(CANDIDATES_DIR.glob("candidates_commons*.csv")):
        for row in read_csv_rows(path):
            merged.setdefault(row["pageid"], row)
    return merged


def write_csv_rows(path: str | Path, rows: Iterable[dict], columns: list[str]) -> None:
    """CSV'yi BOM'lu UTF-8 yazar; Excel/Numbers Türkçe karakterleri doğru gösterir."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
