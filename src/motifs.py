"""Aşama 5: Motif tanıma (klasik yöntemler).

Planlanan yöntem:
- Aday bölgeler morfoloji aşamasındaki bileşenlerden gelir. İç içe çok renkli motifler
  bbox yakınlığına göre gruplanır.
- Öznitelikler: log-ölçekli Hu momentleri, kontur ölçüleri (dairesellik, solidity,
  extent, en-boy, köşe sayısı), yatay/dikey ayna simetri skorları, 64x64 maskede HOG,
  kontur Fourier tanımlayıcıları.
- Sınıflandırıcılar: k-NN ve SVM. Ek olarak şablon eşleştirme / `matchShapes`.
- Güven eşiğinin altındaki bölgeler `diger` sınıfına atanır.
- Değerlendirmede görsel bazında gruplanmış çapraz doğrulama kullanılır
  (aynı kilimden eğitim/test sızıntısı olmaması için).
"""
from __future__ import annotations

import numpy as np

# Hedef sınıflar (2 haftalık kapsamda en az 6, hedef 8) + bilinmeyenler için "diger".
MOTIF_CLASSES = [
    "elibelinde",
    "kocboynuzu",
    "kurt_agzi",
    "el_parmak_tarak",
    "goz",
    "hac",
    "yildiz",
    "cengel",
    "diger",
]


def extract_features(mask: np.ndarray) -> np.ndarray:
    """İkili motif maskesinden öznitelik vektörü."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")


def group_components(components: list) -> list[list]:
    """Birbirine yakın / iç içe bileşenleri tek motif adayı olarak gruplar."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")


def train_classifier(features: np.ndarray, labels: np.ndarray, groups: np.ndarray):
    """k-NN / SVM eğitir. Model seçimi gruplanmış CV ile yapılır."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")


def predict(model, features: np.ndarray, min_confidence: float) -> list[tuple[str, float]]:
    """(sınıf, güven) listesi. Eşik altı → ("diger", güven)."""
    raise NotImplementedError("Henüz uygulanmadı (plan: Adım 9).")
