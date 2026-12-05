"""Aşama 5: Motif tanıma, klasik yöntemler (kararlar K-020).

Yöntem:
- Örnek = motif kutusu. Kutunun dış halkasındaki baskın palet rengi "zemin" sayılır; kutu içindeki
  diğer renkler motif maskesini oluşturur (çok renkli iç içe motifler tek maskede birleşir).
- Öznitelikler (maske ve temiz etiket haritasından):
  - log-ölçekli Hu momentleri (7)
  - kontur ölçüleri: dairesellik, doluluk (solidity), kaplama (extent), kutu en-boy oranı,
    köşe sayısı, delik sayısı (6)
  - simetri: yatay ayna, dikey ayna, 180° dönme IoU'su (3)
  - 32×32 maskede HOG (324)
  - en büyük konturun Fourier tanımlayıcıları, ölçek/dönme/başlangıçtan bağımsız (10)
  - renk yapısı: kutudaki renk sayısı, motif doluluk oranı (2)
- Sınıflandırıcılar: k-NN (k=3, uzaklık ağırlıklı) ve SVM (RBF, dengeli sınıf ağırlığı);
  standartlaştırma ile.
- Değerlendirme: kilim grubuna göre gruplanmış çapraz doğrulama (aynı kilimden sızıntı yok).
- Aday üretimi (işlem hattı): motif ölçeğindeki bileşen kutuları + birbirine değen/iç içe
  bileşen gruplarının kutuları. Güven eşiğinin altı ve "motif değil" sınıfı çizilmez.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from skimage.feature import hog

# Tanıma sınıfları (K-020): 8 temel + veri setinde sık görülen 4 motif + küpe (kullanıcı önerisi)
# + bilinmeyenler için "diger".
# Bilgi tabanı 21 motifi kapsar; tanınmayanlar uygulamada "diger" olarak gösterilir.
MOTIF_CLASSES = [
    "elibelinde",
    "kocboynuzu",
    "kurt_agzi",
    "el_parmak_tarak",
    "goz",
    "hac",
    "yildiz",
    "cengel",
    "muska",
    "su_yolu",
    "akrep",
    "hayat_agaci",
    "kupe",
    "diger",
]
NEGATIVE = "motif_degil"    # etiketlenmemiş aday bölgeler (eğitimde negatif örnek)
MASK_SIZE = 32


@dataclass
class Candidate:
    bbox: tuple[int, int, int, int]   # x, y, w, h
    source: str                        # "bilesen" ya da "grup"


# --- Maske ve öznitelikler -------------------------------------------------------------------
def motif_mask(labels: np.ndarray, bbox: tuple[int, int, int, int]) -> np.ndarray:
    """Kutu içindeki motif maskesi: kutunun dış halkasındaki baskın renk dışındaki pikseller."""
    x, y, w, h = bbox
    return crop_mask(labels[y:y + h, x:x + w])


def crop_mask(crop: np.ndarray) -> np.ndarray:
    """Etiket kesitinin motif maskesi (bkz. motif_mask); döndürülmüş/aynalanmış kesitlerde de kullanılır."""
    if crop.size == 0:
        return np.zeros((1, 1), np.uint8)
    ring = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
    vals, counts = np.unique(ring, return_counts=True)
    background = vals[np.argmax(counts)]
    return (crop != background).astype(np.uint8)


def _hu(mask: np.ndarray) -> np.ndarray:
    hu = cv2.HuMoments(cv2.moments(mask, binaryImage=True)).ravel()
    return -np.sign(hu) * np.log10(np.abs(hu) + 1e-30)


def _fourier(contour: np.ndarray, n: int = 10) -> np.ndarray:
    pts = contour.reshape(-1, 2).astype(np.float64)
    if len(pts) < 8:
        return np.zeros(n)
    idx = np.linspace(0, len(pts) - 1, 128).astype(int)       # yeniden örnekle (uzunluktan bağımsız)
    z = pts[idx, 0] + 1j * pts[idx, 1]
    F = np.fft.fft(z - z.mean())
    mag = np.abs(F[1:n + 1])
    return mag / (mag[0] + 1e-9)                               # ölçekten bağımsız


def _symmetry(mask: np.ndarray) -> list[float]:
    def iou(a, b):
        u = np.logical_or(a, b).sum()
        return float(np.logical_and(a, b).sum() / u) if u else 0.0
    m = mask > 0
    return [iou(m, m[:, ::-1]), iou(m, m[::-1, :]), iou(m, m[::-1, ::-1])]


def extract_features(mask: np.ndarray, label_crop: np.ndarray | None = None) -> np.ndarray:
    """Motif maskesinden öznitelik vektörü (352 boyut)."""
    m = (mask > 0).astype(np.uint8)
    h, w = m.shape
    feats: list[float] = list(_hu(m))
    contours, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if contours:
        big = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(big)
        perim = cv2.arcLength(big, True)
        hull = cv2.contourArea(cv2.convexHull(big))
        holes = int(sum(1 for hh in hier[0] if hh[3] != -1)) if hier is not None else 0
        verts = len(cv2.approxPolyDP(big, 0.02 * perim, True)) if perim > 0 else 0
        feats += [4 * np.pi * area / (perim ** 2 + 1e-9), area / (hull + 1e-9), m.mean(),
                  w / max(h, 1), min(verts, 40) / 40, min(holes, 20) / 20]
        feats += list(_fourier(big))
    else:
        feats += [0.0] * 16
    feats += _symmetry(m)
    small = cv2.resize(m.astype(np.float32), (MASK_SIZE, MASK_SIZE), interpolation=cv2.INTER_AREA)
    feats += list(hog(small, orientations=9, pixels_per_cell=(8, 8), cells_per_block=(2, 2),
                      feature_vector=True))
    n_colors = len(np.unique(label_crop)) if label_crop is not None else 0
    feats += [min(n_colors, 12) / 12, float(m.mean())]
    return np.nan_to_num(np.asarray(feats, np.float32), nan=0.0, posinf=0.0, neginf=0.0)


def box_features(labels: np.ndarray, bbox: tuple[int, int, int, int]) -> np.ndarray:
    x, y, w, h = bbox
    return extract_features(motif_mask(labels, bbox), labels[y:y + h, x:x + w])


# --- Aday üretimi -----------------------------------------------------------------------------
def iou(a: tuple, b: tuple) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union else 0.0


def group_components(components: list, image_area: int | None = None,
                     min_frac: float = 0.0004, max_frac: float = 0.06) -> list[Candidate]:
    """Motif adayları: motif ölçeğindeki bileşen kutuları + iç içe/örtüşen bileşen gruplarının kutuları.

    Alan oranı [min_frac, max_frac] dışındaki kutular atılır (zemin alanları ve kırıntılar).
    """
    if not components:
        raise NotImplementedError("Bileşen yok: önce morfoloji aşaması çalışmalı.")
    if image_area is None:
        xs = [c.bbox[0] + c.bbox[2] for c in components]
        ys = [c.bbox[1] + c.bbox[3] for c in components]
        image_area = max(xs) * max(ys)
    lo, hi = min_frac * image_area, max_frac * image_area
    boxes = [c.bbox for c in components if lo <= c.bbox[2] * c.bbox[3] <= hi]
    cands = [Candidate(b, "bilesen") for b in boxes]
    # Gruplama: kutuları örtüşen bileşenleri birleştir (union-find)
    n = len(boxes)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    order = sorted(range(n), key=lambda i: boxes[i][0])
    for a_i, i in enumerate(order):
        xi, yi, wi, hi_ = boxes[i]
        for j in order[a_i + 1:]:
            xj, yj, wj, hj = boxes[j]
            if xj > xi + wi:
                break
            if yj < yi + hi_ and yi < yj + hj:
                small, big = sorted((wi * hi_, wj * hj))
                if small / big > 0.15:                    # benzer ölçekteki örtüşenler
                    parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        if len(members) < 2:
            continue
        x0 = min(boxes[i][0] for i in members)
        y0 = min(boxes[i][1] for i in members)
        x1 = max(boxes[i][0] + boxes[i][2] for i in members)
        y1 = max(boxes[i][1] + boxes[i][3] for i in members)
        if lo <= (x1 - x0) * (y1 - y0) <= hi:
            cands.append(Candidate((x0, y0, x1 - x0, y1 - y0), "grup"))
    return cands


def nms(dets: list[dict], thr: float = 0.3) -> list[dict]:
    """Güvene göre sıralı, örtüşmesi `thr`'yi aşan düşük güvenli tespitleri eler."""
    keep: list[dict] = []
    for d in sorted(dets, key=lambda d: -d["guven"]):
        if all(iou(d["bbox"], k["bbox"]) < thr for k in keep):
            keep.append(d)
    return keep


# --- Sınıflandırıcı ---------------------------------------------------------------------------
def make_classifier(kind: str, features: str = "klasik"):
    """`features="dinov2"`: L2 normlu ağ öznitelikleri; k-NN kosinüs uzaklığıyla, ölçeklemesiz (K-024)."""
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    if kind == "knn" and features == "dinov2":
        return KNeighborsClassifier(n_neighbors=3, weights="distance", metric="cosine")
    if kind == "knn":
        return make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=3, weights="distance"))
    if kind == "svm":
        return make_pipeline(StandardScaler(), SVC(kernel="rbf", C=10, gamma="scale",
                                                   class_weight="balanced", probability=True,
                                                   random_state=42))
    raise ValueError(kind)


def train_classifier(features: np.ndarray, labels: np.ndarray, groups: np.ndarray, kind: str = "svm"):
    """Tüm veriyle eğitilmiş sınıflandırıcı (gruplar yalnızca değerlendirmede kullanılır)."""
    model = make_classifier(kind)
    model.fit(features, labels)
    return model


def predict(model, features: np.ndarray, min_confidence: float) -> list[tuple[str, float]]:
    """(sınıf, güven) listesi. Güven eşiğin altındaysa sınıf "diger"."""
    proba = model.predict_proba(features)
    classes = model.classes_
    out = []
    for p in proba:
        i = int(np.argmax(p))
        cls, conf = str(classes[i]), float(p[i])
        out.append((cls if conf >= min_confidence else "diger", conf))
    return out
