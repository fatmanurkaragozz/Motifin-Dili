#!/usr/bin/env python3
"""Motif tanıma: veri hazırlama, gruplanmış çapraz doğrulama, son model (plan Adım 9, K-020).

Veri:
- Etiketler: annotations/motifler.csv (yalnızca durum=tamam olan görseller; kullanıcı kontrolünden
  geçmiş kutular). Görseller: synthetic/kaynak/ (düzleştirilmiş Commons kilimleri).
- Her görsel işlem hattıyla aynı ayarlarla işlenir: süzgeç → kuantalama → çoğunluk temizliği.
- Pozitif örnek = etiket kutusu. Negatif örnek ("motif_degil") = hiçbir etiketle örtüşmeyen
  (IoU < 0,1 ve merkezi etiket kutusunda değil) aday bölgeler; görsel başına en çok 2 × pozitif.
  Not: kullanıcının etiketlemediği gerçek motifler de negatif olabilir (etiket gürültüsü).

Ölçümler (kilim grubuna göre gruplanmış k katlı CV; aynı kilimin örnekleri aynı katta):
1. Tür sınıflandırması: yalnız pozitif örnekler, motif sınıfları arasında. Makro-F1, doğruluk,
   sınıf başına P/R/F1, karışıklık matrisi; taban: çoğunluk sınıfı. Örneği 2'den az kilimde olan
   sınıflar ayrıca raporlanır (gruplanmış CV'de test edilemez).
2. Tespit: pozitif + negatif; "motif mi?" ikili P/R ve tüm sınıflarda makro-F1.
3. Aday kapsaması: etiket kutularının ne kadarı bir adayla (IoU ≥ 0,5 / 0,3) yakalanıyor.

Çıktılar: outputs/eval/motif_*.csv/json/png, outputs/model/motif_<tür>.joblib

Kullanım:
    python scripts/train_motifs.py
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import cv2
import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, METADATA_CSV, OUTPUTS_DIR, SEED, SYNTHETIC_DIR  # noqa: E402
from src.frequency import auto_sigma, gaussian_lowpass, sigma_to_cutoff  # noqa: E402
from src.io_utils import read_csv_rows, read_image, write_csv_rows  # noqa: E402
from src.morphology import auto_params, clean_label_map, extract_components  # noqa: E402
from src.motifs import NEGATIVE, box_features, group_components, iou, make_classifier  # noqa: E402
from src.quantize import quantize  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
MODEL_DIR = OUTPUTS_DIR / "model"


def label_map(img: np.ndarray) -> np.ndarray:
    q = quantize(gaussian_lowpass(img, sigma_to_cutoff(auto_sigma(img.shape))), diagnostics=False)
    return clean_label_map(q.labels, method="cogunluk")


def build_dataset(rng: np.random.Generator) -> tuple[list[dict], dict]:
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
                            "kaynak": b.get("kaynak", ""), "x": box_features(L, bb)})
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
                            "kaynak": "aday", "x": box_features(L, negs[j].bbox)})
        print(f"  {sid}: {len(gts)} motif, {len(take)} negatif (aday {len(cands)})", flush=True)
    return samples, coverage


def grouped_cv(X, y, groups, kind: str, n_splits: int):
    from sklearn.model_selection import GroupKFold
    pred = np.empty(len(y), dtype=object)
    proba_max = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=n_splits).split(X, y, groups):
        model = make_classifier(kind).fit(X[tr], y[tr])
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


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--folds", type=int, default=5)
    args = p.parse_args(argv)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    samples, coverage = build_dataset(rng)
    X = np.stack([s["x"] for s in samples])
    y = np.array([s["sinif"] for s in samples], dtype=object)
    g = np.array([s["grup"] for s in samples], dtype=object)
    pos = y != NEGATIVE

    groups_per_class = {c: len({s["grup"] for s in samples if s["sinif"] == c}) for c in set(y[pos])}
    testable = sorted(c for c, n in groups_per_class.items() if n >= 2)
    n_groups = len(set(g[pos]))
    folds = min(args.folds, n_groups)
    summary: dict = {"ornek": {"pozitif": int(pos.sum()), "negatif": int((~pos).sum()),
                               "kilim_grubu": n_groups, "kat": folds},
                     "sinif_ornek": dict(Counter(y[pos])), "sinif_kilim": groups_per_class,
                     "gruplu_cv_ile_olculemeyen": sorted(c for c, n in groups_per_class.items() if n < 2),
                     "aday_kapsamasi": {"iou>=0.5": round(coverage["iou50"] / max(coverage["n"], 1), 3),
                                        "iou>=0.3": round(coverage["iou30"] / max(coverage["n"], 1), 3),
                                        "n": coverage["n"]}}
    majority = Counter(y[pos]).most_common(1)[0][0]
    rows = []
    for kind in ("knn", "svm"):
        # 1) Tür: yalnız pozitif, yalnız en az 2 kilimde görülen sınıflar
        mask = pos & np.isin(y, testable)
        pred, conf = grouped_cv(X[mask], y[mask], g[mask], kind, folds)
        rep = report(y[mask], pred, testable)
        base = report(y[mask], np.array([Counter(y[mask]).most_common(1)[0][0]] * mask.sum(), dtype=object), testable)
        summary[f"tur_{kind}"] = {**rep, "taban_cogunluk_makro_f1": base["makro_f1"],
                                  "taban_cogunluk_dogruluk": base["dogruluk"]}
        plot_confusion(y[mask], pred, testable, EVAL_DIR / f"motif_karisiklik_{kind}.png",
                       f"Motif türü ({kind.upper()}), gruplanmış CV")
        # 2) Tespit: pozitif + negatif
        dmask = np.isin(y, testable + [NEGATIVE])
        dpred, _ = grouped_cv(X[dmask], y[dmask], g[dmask], kind, folds)
        is_m, pred_m = y[dmask] != NEGATIVE, dpred != NEGATIVE
        tp = int((is_m & pred_m).sum())
        summary[f"tespit_{kind}"] = {
            "motif_kesinlik": round(tp / max(pred_m.sum(), 1), 3), "motif_duyarlilik": round(tp / max(is_m.sum(), 1), 3),
            **{k: v for k, v in report(y[dmask], dpred, testable + [NEGATIVE]).items() if k != "sinif"}}
        for s_i, (yt, yp, c) in enumerate(zip(y[mask], pred, conf)):
            rows.append({"model": kind, "dogru": yt, "tahmin": yp, "guven": round(float(c), 3)})
        # Son model: tüm sınıflar (test edilemeyenler dahil) + negatif
        model = make_classifier(kind).fit(X, y)
        joblib.dump({"model": model, "siniflar": list(model.classes_), "negatif": NEGATIVE,
                     "oznitelik_boyutu": X.shape[1]}, MODEL_DIR / f"motif_{kind}.joblib")
    summary["taban_sinif"] = majority
    write_csv_rows(EVAL_DIR / "motif_tahminler.csv", rows, ["model", "dogru", "tahmin", "guven"])
    (EVAL_DIR / "ozet_motif.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if not k.startswith("tur_") or True}, ensure_ascii=False, indent=1)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
