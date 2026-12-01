"""Proje genelindeki yollar ve varsayılan parametreler.

Bütün aşamalar parametrelerini buradan okur. Böylece raporda hangi değerlerle
çalışıldığı tek bir yerden izlenebilir.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# --- Yollar ---------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]

DATASET_DIR = ROOT / "kilim_dataset"
RAW_DIR = DATASET_DIR / "raw"              # indirilen orijinaller (üzerine yazılmaz)
FRONTAL_DIR = DATASET_DIR / "frontal"      # düz karşıdan seçilenler
OBLIQUE_DIR = DATASET_DIR / "oblique"      # eğik / gerçek ortam
KISMI_DIR = DATASET_DIR / "kismi"          # kilimin yalnızca bir bölümü görünen gerçek fotoğraflar
SYNTHETIC_DIR = DATASET_DIR / "synthetic"  # frontal'dan üretilen homografi versiyonları
CROPS_DIR = DATASET_DIR / "crops"          # çok kilimli fotoğraflardan kırpılan tek kilimler
CANDIDATES_DIR = DATASET_DIR / "candidates"
METADATA_CSV = DATASET_DIR / "metadata.csv"

DATA_DIR = ROOT / "data"
KNOWLEDGE_BASE_PATH = DATA_DIR / "bilgi_tabani.json"
OUTPUTS_DIR = ROOT / "outputs"
DOCS_DIR = ROOT / "docs"

# `kilim_grubu`: aynı kilimin farklı fotoğrafları aynı kodu taşır (docs/kararlar.md K-008).
METADATA_COLUMNS = [
    "id", "dosya", "kaynak_url", "lisans", "erisim_tarihi",
    "bolge", "tur", "cozunurluk", "guvenilirlik", "not", "kilim_grubu",
]

# Tekrarlanabilirlik için tek global tohum; görsel başına tohumlar bundan türetilir.
SEED = 42


@dataclass(frozen=True)
class PipelineConfig:
    """Görüntü işleme hattının varsayılan parametreleri."""

    # Bellek/süre sınırı: işleme bu çözünürlükte yapılır, son warp orijinalde.
    max_side_process: int = 2000
    max_side_corners: int = 1000
    # Renk kuantalama
    k_min: int = 3
    k_max: int = 12
    kmeans_sample: int = 30_000
    silhouette_sample: int = 5_000
    seed: int = SEED


@dataclass(frozen=True)
class DatasetConfig:
    """Veri toplama ve eleme parametreleri."""

    min_short_edge: int = 800          # seçme kriteri: kısa kenar en az 800 px
    hash_hamming_threshold: int = 6    # imagehash ile kopya eşiği
    request_delay_s: float = 2.0       # sunucuları yormamak için istekler arası bekleme
    max_retries: int = 5
    timeout_s: float = 30.0


def user_agent(tool: str = "kilim-dataset-collector", version: str = "0.1") -> str:
    """HTTP istekleri için User-Agent.

    Varsayılan olarak kişisel bilgi içermez. Wikimedia, iletişim bilgisi
    eklenmesini önerir; istenirse `COLLECTOR_CONTACT` ortam değişkeniyle eklenir.
    """
    contact = os.environ.get("COLLECTOR_CONTACT", "").strip()
    info = "educational research script"
    if contact:
        info += f"; {contact}"
    return f"{tool}/{version} ({info})"
