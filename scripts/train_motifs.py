#!/usr/bin/env python3
"""Motif tanıma: veri hazırlama, gruplanmış çapraz doğrulama, son model (plan Adım 9, K-020, K-024).

Veri:
- Etiketler: annotations/motifler.csv (yalnızca durum=tamam olan görseller; kullanıcı kontrolünden
  geçmiş kutular). Görseller: synthetic/kaynak/ (düzleştirilmiş Commons kilimleri).
- Her görsel işlem hattıyla aynı ayarlarla işlenir: süzgeç → kuantalama → çoğunluk temizliği.
- Pozitif örnek = etiket kutusu. Negatif örnek ("motif_degil") = hiçbir etiketle örtüşmeyen
  (IoU < 0,1 ve merkezi etiket kutusunda değil) aday bölgeler; görsel başına en çok 2 × pozitif.
  Not: kullanıcının etiketlemediği gerçek motifler de negatif olabilir (etiket gürültüsü).

Öznitelikler (`--oznitelik`, virgülle birden çok):
- klasik: Hu momentleri, kontur ölçüleri, simetri, HOG, Fourier tanımlayıcıları, renk sayısı (352 boyut).
- dinov2: hazır eğitilmiş DINOv2 ViT-S/14 CLS vektörü (384 boyut, kosinüs k-NN); yalnız karşılaştırma
  amaçlıdır, ağ eğitilmez (src/deep_features.py).
- birlesik: ikisinin yan yana birleşimi.

Çoğaltma (`--cogaltma`): yalnız eğitim katındaki pozitiflere yatay/dikey aynalama ve 180° döndürme
eklenir. Test katına girmez (sızıntı yok). 90° döndürme kullanılmaz: dik duran motiflerin yönü anlamlıdır.

Ölçümler (kilim grubuna göre gruplanmış k katlı CV; aynı kilimin örnekleri aynı katta; katlar öznitelikten
bağımsızdır, üç öznitelik türü aynı katlarla ölçülür):
1. Tür sınıflandırması: yalnız pozitif örnekler, en az 2 kilimde görülen sınıflar. Makro-F1, doğruluk,
   sınıf başına P/R/F1, karışıklık matrisi; taban: çoğunluk sınıfı.
2. Tespit: pozitif + negatif; "motif mi?" ikili P/R ve tüm sınıflarda makro-F1.
3. Aday kapsaması: etiket kutularının ne kadarı bir adayla (IoU ≥ 0,5 / 0,3) yakalanıyor.

Çıktılar: outputs/eval/ozet_motif[_<etiket>].json, motif_karisiklik_<model>[_<etiket>].png,
motif_karsilastirma.csv (birden çok koşu), outputs/model/motif_<model>[_<etiket>].joblib.
Etiket: öznitelik + çoğaltma (ör. "dinov2_cog"); klasik ve çoğaltmasız koşu eski dosya adlarını kullanır.

Kullanım:
    python scripts/train_motifs.py
    python scripts/train_motifs.py --oznitelik klasik,dinov2,birlesik --cogaltma
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, METADATA_CSV, OUTPUTS_DIR, SEED, SYNTHETIC_DIR  # noqa: E402
from src.frequency import auto_sigma, gaussian_lowpass, sigma_to_cutoff  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows  # noqa: E402
from src.morphology import auto_params, clean_label_map, extract_components  # noqa: E402
from src.motifs import (NEGATIVE, box_features, crop_mask, extract_features, group_components,  # noqa: E402
                        iou, make_classifier)
from src.quantize import quantize  # noqa: E402

import cv2  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
MODEL_DIR = OUTPUTS_DIR / "model"
FEATURE_KINDS = ("klasik", "dinov2", "birlesik")
AUG_TRANSFORMS = ("yatay", "dikey", "r180")


def label_map(img: np.ndarray) -> np.ndarray:
    q = quantize(gaussian_lowpass(img, sigma_to_cutoff(auto_sigma(img.shape))), diagnostics=False)
    return clean_label_map(q.labels, method="cogunluk")


def _transform(arr: np.ndarray, t: str) -> np.ndarray:
    from src.deep_features import apply_transform  # torch gerektirmez
    return apply_transform(arr, t)


def klasik_aug(L: np.ndarray, bbox) -> np.ndarray:
    """Pozitif kutunun aynalanmış/döndürülmüş kesitlerinden klasik öznitelikler (3 satır)."""
    x, y, w, h = bbox
    crop = L[y:y + h, x:x + w]
    return np.stack([extract_features(crop_mask(c), c) for c in (_transform(crop, t) for t in AUG_TRANSFORMS)])


def build_dataset(rng: np.random.Generator, augment: bool) -> tuple[list[dict], dict]:
    status = {r["id"]: r for r in read_csv_rows(DATASET_DIR / "annotations" / "motifler_durum.csv")}
    boxes = [b for b in read_csv_rows(DATASET_DIR / "annotations" / "motifler.csv")
             if status.get(b["id"], {}).get("durum") == "tamam"]
    meta = {r["id"]: r for r in read_csv_rows(METADATA_CSV)}
    by_img: dict[str, list[dict]] = {}
    for b in boxes:
        by_img.setdefault(b["id"], []).append(b)
    samples, coverage = [], {"n": 0, "iou50": 0, "iou30": 0}
    for sid, bs in sorted(by_img.items()):
        img = read_image(SYNTHETIC_DIR / "kaynak" / f"{sid}.jpg")
        L = label_map(img)
        group = meta.get(sid, {}).get("kilim_grubu") or sid
        gts = [(int(b["x"]), int(b["y"]), int(b["w"]), int(b["h"])) for b in bs]
        for b, bb in zip(bs, gts):
            samples.append({"id": sid, "grup": group, "sinif": b["sinif"], "bbox": bb,
                            "kaynak": b.get("kaynak", ""), "x": box_features(L, bb),
                            "aug": klasik_aug(L, bb) if augment else None})
        _, min_area = auto_params(L.shape)
        cands = group_components(extract_components(L, min_area), image_area=L.size)
        for bb in gts:                                   # aday kapsaması
            best = max((iou(bb, c.bbox) for c in cands), default=0.0)
            coverage["n"] += 1
            coverage["iou50"] += best >= 0.5
            coverage["iou30"] += best >= 0.3

        def inside_gt(c):
            cx, cy = c.bbox[0] + c.bbox[2] / 2, c.bbox[1] + c.bbox[3] / 2
            return any(g[0] <= cx <= g[0] + g[2] and g[1] <= cy <= g[1] + g[3] for g in gts)
        negs = [c for c in cands if max((iou(c.bbox, g) for g in gts), default=0) < 0.1 and not inside_gt(c)]
        take = rng.permutation(len(negs))[: 2 * len(gts)]
        for j in take:
            samples.append({"id": sid, "grup": group, "sinif": NEGATIVE, "bbox": negs[j].bbox,
                            "kaynak": "aday", "x": box_features(L, negs[j].bbox), "aug": None})
        print(f"  {sid}: {len(gts)} motif, {len(take)} negatif (aday {len(cands)})", flush=True)
    return samples, coverage


SABLON_CSV = DATASET_DIR / "sablonlar" / "sablonlar.csv"
SABLON_HARIC = {"46540624"}          # "Tree of Life (Hayat Agaci).JPG": kilim fotoğrafı, temiz çizim değil
SABLON_SUTUN = {"18127654": 4}       # dört figür bitişik karelerde: eşit sütunlara bölünür


def split_template(img: np.ndarray, columns: int | None = None) -> list[tuple[int, int, int, int]]:
    """Çizimi motif varyantlarına ayırır: zeminden ayrılan bölgeler (yakın parçalar birleştirilir),
    başka bir kesitin içinde kalan kesitler atılır."""
    H, W = img.shape[:2]
    if columns:
        w = W // columns
        return [(i * w, 0, w, H) for i in range(columns)]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    border = np.concatenate([bw[0], bw[-1], bw[:, 0], bw[:, -1]])
    if (border > 0).mean() < 0.5:                       # kenar koyuysa motif açık renktir
        bw = 255 - bw
    ink = (bw == 0).astype(np.uint8)
    k = max(5, int(0.06 * min(H, W)))
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(ink, np.ones((k, k), np.uint8)), 8)
    boxes = [tuple(int(v) for v in st[i][:4]) for i in range(1, n) if st[i][4] > 0.01 * H * W]
    if not boxes or (len(boxes) == 1 and boxes[0][2] * boxes[0][3] > 0.85 * H * W):
        return [(0, 0, W, H)]

    def inside(a, b):                                   # a büyük ölçüde b'nin içinde mi
        ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
        return ix * iy > 0.8 * a[2] * a[3] and b[2] * b[3] > a[2] * a[3]
    boxes = [a for a in boxes if not any(inside(a, b) for b in boxes if b is not a)]
    return sorted(boxes, key=lambda b: (b[1] // max(1, H // 4), b[0]))


def template_samples(augment: bool) -> list[dict]:
    """Commons motif çizimlerinden yalnız eğitimde kullanılan örnekler (K-026)."""
    if not SABLON_CSV.exists():
        raise SystemExit("Şablon yok: önce scripts/download_templates.py")
    out = []
    for r in read_csv_rows(SABLON_CSV):
        if r["pageid"] in SABLON_HARIC:
            continue
        img = read_image(DATASET_DIR / r["dosya"])
        for j, (x, y, w, h) in enumerate(split_template(img, SABLON_SUTUN.get(r["pageid"]))):
            crop = img[y:y + h, x:x + w]
            m = max(4, int(0.12 * max(w, h)))            # zemin halkası (motif_mask için) aynı renkte dolgu
            bg = [int(v) for v in np.median(np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]]), axis=0)]
            pad = cv2.copyMakeBorder(crop, m, m, m, m, cv2.BORDER_CONSTANT, value=bg)
            L = label_map(pad)
            bb = (m, m, w, h)
            out.append({"id": f"sablon_{r['pageid']}_{j}", "grup": "sablon", "sinif": r["sinif"], "bbox": bb,
                        "kaynak": "sablon", "sablon": True, "image": pad, "x": box_features(L, bb),
                        "aug": klasik_aug(L, bb) if augment else None})
    print(f"  şablon: {len(out)} kesit ({len(set(s['sinif'] for s in out))} sınıf)", flush=True)
    return out


def dinov2_features(samples: list[dict], augment: bool) -> tuple[np.ndarray, list]:
    """Görsel başına önbellekli DINOv2 öznitelikleri; çoğaltmada pozitiflerin dönüşümleri de."""
    from src.deep_features import DIM, box_deep_features
    X = np.zeros((len(samples), DIM), np.float32)
    aug: list = [None] * len(samples)
    by_id: dict[str, list[int]] = {}
    for i, s in enumerate(samples):
        by_id.setdefault(s["id"], []).append(i)
    for sid, idx in by_id.items():
        img = samples[idx[0]].get("image")
        img = img if img is not None else read_image(SYNTHETIC_DIR / "kaynak" / f"{sid}.jpg")
        X[idx] = box_deep_features(img, [samples[i]["bbox"] for i in idx], cache_id=sid)
        if augment:
            pos = [i for i in idx if samples[i]["sinif"] != NEGATIVE]
            per_t = [box_deep_features(img, [samples[i]["bbox"] for i in pos], cache_id=sid, transform=t)
                     for t in AUG_TRANSFORMS]
            for k, i in enumerate(pos):
                aug[i] = np.stack([m[k] for m in per_t])
        print(f"  dinov2 {sid}: {len(idx)} kesit", flush=True)
    return X, aug


def feature_matrix(samples: list[dict], kind: str, augment: bool, cache: dict) -> tuple[np.ndarray, list]:
    if kind not in cache:
        if kind == "klasik":
            cache[kind] = (np.stack([s["x"] for s in samples]), [s["aug"] for s in samples])
        elif kind == "dinov2":
            cache[kind] = dinov2_features(samples, augment)
        elif kind == "birlesik":
            Xk, Ak = feature_matrix(samples, "klasik", augment, cache)
            Xd, Ad = feature_matrix(samples, "dinov2", augment, cache)
            A = [None if a is None else np.hstack([a, b]) for a, b in zip(Ak, Ad)]
            cache[kind] = (np.hstack([Xk, Xd]), A)
        else:
            raise ValueError(kind)
    return cache[kind]


def _fit(kind: str, feats: str, X, y, aug, extra=None):
    """Eğitim katı + (varsa) pozitiflerin çoğaltılmış kopyaları + (varsa) yalnız eğitimlik şablonlar."""
    if extra is not None:                                # (X, y, aug) — şablonlar, teste hiç girmez
        eX, ey, eaug = extra
        X, y = np.vstack([X, eX]), np.concatenate([y, ey])
        aug = None if aug is None else list(aug) + list(eaug if eaug is not None else [None] * len(ey))
    pairs = [(a, lab) for a, lab in zip(aug, y) if a is not None] if aug is not None else []
    if pairs:
        X = np.vstack([X] + [a for a, _ in pairs])
        y = np.concatenate([y] + [np.array([lab] * len(a), dtype=object) for a, lab in pairs])
    return make_classifier(kind, "dinov2" if feats == "dinov2" else "klasik").fit(X, y)


def grouped_cv(X, y, groups, kind: str, feats: str, n_splits: int, aug=None, extra=None):
    from sklearn.model_selection import GroupKFold
    pred = np.empty(len(y), dtype=object)
    proba_max = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=n_splits).split(X, y, groups):
        model = _fit(kind, feats, X[tr], y[tr], [aug[i] for i in tr] if aug is not None else None, extra)
        p = model.predict_proba(X[te])
        pred[te] = model.classes_[np.argmax(p, axis=1)]
        proba_max[te] = p.max(axis=1)
    return pred, proba_max


def report(y_true, y_pred, labels) -> dict:
    from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    return {"dogruluk": round(float(accuracy_score(y_true, y_pred)), 3),
            "makro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 3),
            "sinif": {c: {"p": round(float(a), 3), "r": round(float(b), 3), "f1": round(float(d), 3), "n": int(e)}
                      for c, a, b, d, e in zip(labels, p, r, f, s)}}


def plot_confusion(y_true, y_pred, labels, path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import confusion_matrix
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    norm = cm / np.maximum(cm.sum(axis=1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(0.55 * len(labels) + 2.5, 0.5 * len(labels) + 2), dpi=130)
    ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)                # tek tonlu sıralı ölçek
    for i in range(len(labels)):
        for j in range(len(labels)):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=8,
                        color="white" if norm[i, j] > 0.6 else "#191919")
    ax.set_xticks(range(len(labels)), labels, rotation=60, ha="right", fontsize=8)
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    ax.set_xlabel("tahmin")
    ax.set_ylabel("doğru")
    ax.set_title(title, loc="left", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def evaluate(samples, coverage, feats: str, augment: bool, folds_arg: int, cache: dict,
             templates: bool = False) -> dict:
    tag = "" if (feats == "klasik" and not augment and not templates) else \
        f"_{feats}{'_cog' if augment else ''}{'_sab' if templates else ''}"
    X, aug = feature_matrix(samples, feats, augment, cache)
    aug = aug if augment else None
    y = np.array([s["sinif"] for s in samples], dtype=object)
    g = np.array([s["grup"] for s in samples], dtype=object)
    tm = np.array([bool(s.get("sablon")) for s in samples])     # şablonlar: yalnız eğitim
    pos = (y != NEGATIVE) & ~tm

    groups_per_class = {c: len({s["grup"] for s in samples if s["sinif"] == c and not s.get("sablon")})
                        for c in set(y[pos])}
    testable = sorted(c for c, n in groups_per_class.items() if n >= 2)
    n_groups = len(set(g[pos]))
    folds = min(folds_arg, n_groups)
    ext = np.flatnonzero(tm & np.isin(y, testable))              # ölçülebilir sınıfların şablonları
    extra = (X[ext], y[ext], [aug[i] for i in ext] if aug is not None else None) if len(ext) else None
    summary: dict = {"oznitelik": feats, "cogaltma": augment, "sablon": int(tm.sum()), "boyut": int(X.shape[1]),
                     "ornek": {"pozitif": int(pos.sum()), "negatif": int(((y == NEGATIVE) & ~tm).sum()),
                               "kilim_grubu": n_groups, "kat": folds},
                     "sinif_ornek": dict(Counter(y[pos])), "sinif_kilim": groups_per_class,
                     "gruplu_cv_ile_olculemeyen": sorted(c for c, n in groups_per_class.items() if n < 2),
                     "aday_kapsamasi": {"iou>=0.5": round(coverage["iou50"] / max(coverage["n"], 1), 3),
                                        "iou>=0.3": round(coverage["iou30"] / max(coverage["n"], 1), 3),
                                        "n": coverage["n"]}}
    rows = []
    for kind in ("knn", "svm"):
        mask = pos & np.isin(y, testable)
        idx = np.flatnonzero(mask)
        sub_aug = [aug[i] for i in idx] if aug is not None else None
        pred, conf = grouped_cv(X[idx], y[idx], g[idx], kind, feats, folds, sub_aug, extra)
        rep = report(y[idx], pred, testable)
        base = report(y[idx], np.array([Counter(y[idx]).most_common(1)[0][0]] * len(idx), dtype=object), testable)
        summary[f"tur_{kind}"] = {**rep, "taban_cogunluk_makro_f1": base["makro_f1"],
                                  "taban_cogunluk_dogruluk": base["dogruluk"]}
        plot_confusion(y[idx], pred, testable, EVAL_DIR / f"motif_karisiklik_{kind}{tag}.png",
                       f"Motif türü ({kind.upper()}, {feats}{', çoğaltma' if augment else ''}), gruplanmış CV")
        didx = np.flatnonzero(np.isin(y, testable + [NEGATIVE]) & ~tm)
        d_aug = [aug[i] for i in didx] if aug is not None else None
        dpred, _ = grouped_cv(X[didx], y[didx], g[didx], kind, feats, folds, d_aug, extra)
        is_m, pred_m = y[didx] != NEGATIVE, dpred != NEGATIVE
        tp = int((is_m & pred_m).sum())
        summary[f"tespit_{kind}"] = {
            "motif_kesinlik": round(tp / max(pred_m.sum(), 1), 3), "motif_duyarlilik": round(tp / max(is_m.sum(), 1), 3),
            **{k: v for k, v in report(y[didx], dpred, testable + [NEGATIVE]).items() if k != "sinif"}}
        for yt, yp, c in zip(y[idx], pred, conf):
            rows.append({"model": kind, "dogru": yt, "tahmin": yp, "guven": round(float(c), 3)})
        # Son model: tüm sınıflar (test edilemeyenler dahil) + negatif (+ çoğaltma)
        model = _fit(kind, feats, X, y, aug)
        joblib.dump({"model": model, "siniflar": list(model.classes_), "negatif": NEGATIVE,
                     "oznitelik": feats, "cogaltma": augment, "oznitelik_boyutu": X.shape[1]},
                    MODEL_DIR / f"motif_{kind}{tag}.joblib")
    summary["taban_sinif"] = Counter(y[pos]).most_common(1)[0][0]
    write_csv_rows(EVAL_DIR / f"motif_tahminler{tag}.csv", rows, ["model", "dogru", "tahmin", "guven"])
    (EVAL_DIR / f"ozet_motif{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--folds", type=int, default=5)
    p.add_argument("--oznitelik", default="klasik", help="klasik, dinov2, birlesik (virgülle birden çok)")
    p.add_argument("--cogaltma", action="store_true", help="Eğitim katında aynalama + 180° döndürme")
    p.add_argument("--sablon", action="store_true", help="Commons motif çizimleri yalnız eğitim katına eklenir")
    args = p.parse_args(argv)
    kinds = [k.strip() for k in args.oznitelik.split(",") if k.strip()]
    bad = [k for k in kinds if k not in FEATURE_KINDS]
    if bad:
        p.error(f"bilinmeyen öznitelik: {bad}")
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    samples, coverage = build_dataset(np.random.default_rng(SEED), args.cogaltma)
    if args.sablon:
        samples += template_samples(args.cogaltma)
    cache: dict = {}
    table = []
    for feats in kinds:
        s = evaluate(samples, coverage, feats, args.cogaltma, args.folds, cache, args.sablon)
        row = {"oznitelik": feats, "cogaltma": int(args.cogaltma), "sablon": int(args.sablon)}
        for kind in ("knn", "svm"):
            t, d = s[f"tur_{kind}"], s[f"tespit_{kind}"]
            row |= {f"{kind}_dogruluk": t["dogruluk"], f"{kind}_makro_f1": t["makro_f1"],
                    f"{kind}_kesinlik": d["motif_kesinlik"], f"{kind}_duyarlilik": d["motif_duyarlilik"]}
        row |= {f"f1_{c}": v["f1"] for c, v in s["tur_knn"]["sinif"].items()}
        table.append(row)
        print(json.dumps({k: row[k] for k in list(row)[:10]}, ensure_ascii=False), flush=True)
    if len(table) > 1 or args.cogaltma or args.sablon:
        out = EVAL_DIR / f"motif_karsilastirma{'_cog' if args.cogaltma else ''}{'_sab' if args.sablon else ''}.csv"
        write_csv_rows(out, table, list(dict.fromkeys(k for r in table for k in r)))
        print(f"Yazıldı: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
