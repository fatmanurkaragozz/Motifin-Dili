#!/usr/bin/env python3
"""Frekans süzgeci ve renk kuantalama ölçümü (plan Adım 7, kararlar K-018).

1. Süzgeç etkisi (53 temiz kaynak kilim, synthetic/kaynak): σ = 0 (süzgeçsiz), otomatik, 3 px.
   - Sadakat: özgün görüntü ile kuantalanmış görüntü arasında piksel başına CIEDE2000 (ortalama, %95).
   - Temizlik: sınır pikseli oranı (4-komşusundan biri farklı etiketli) ve 20 px'ten küçük
     bağlantılı bileşenlerin (kırıntı) megapiksel başına sayısı.
   - K ve tanı amaçlı dirsek/silhouette K'leri (otomatik σ için).
2. Kararlılık: kaynağın sentetik "tam (kolay)" sürümü doğru köşelerle düzeltilip aynı yolla
   kuantalanır. Paletler karşılaştırılır: K farkı, kaynak paletinin her rengine en yakın sentetik
   palet rengi (piksel payı ağırlıklı ΔE00), piksel başına ΔE00 (kuantalanmış iki görüntü arasında).
   Sentetikte fotometrik bozulma (parlaklık, renk sıcaklığı, gölge) olduğu için fark sıfır olmaz.
3. Motif tekrar aralığı: otokorelasyonla bulunabildiği kaynak oranı ve değerler.

Çıktılar: outputs/eval/kuantalama_{suzgec,kararlilik}.csv, ozet_kuantalama.json

Kullanım:
    python scripts/eval_quantize.py [--limit 10]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR, SYNTHETIC_DIR  # noqa: E402
from src.frequency import auto_sigma, estimate_period, gaussian_lowpass, sigma_to_cutoff  # noqa: E402
from src.io_utils import read_csv_rows, read_image, resize_max_side, write_csv_rows  # noqa: E402
from src.quantize import quantize, to_lab_float  # noqa: E402
from src.synthetic import body_corners  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
SIDE = 1000              # ölçüm çözünürlüğü (uzun kenar)
DE_SIDE = 400            # CIEDE2000 hesap çözünürlüğü (hız için)


def lowpass(img: np.ndarray, sigma: float) -> np.ndarray:
    return img if sigma <= 0 else gaussian_lowpass(img, sigma_to_cutoff(sigma))


def fidelity(original: np.ndarray, quantized: np.ndarray) -> tuple[float, float]:
    a, _ = resize_max_side(original, DE_SIDE)
    b = cv2.resize(quantized, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST)
    de = deltaE_ciede2000(to_lab_float(a).reshape(-1, 3), to_lab_float(b).reshape(-1, 3))
    return float(de.mean()), float(np.percentile(de, 95))


def cleanliness(labels: np.ndarray, min_area: int = 20) -> tuple[float, float]:
    """(sınır pikseli oranı, megapiksel başına kırıntı sayısı)."""
    diff = np.zeros(labels.shape, bool)
    diff[:, 1:] |= labels[:, 1:] != labels[:, :-1]
    diff[1:, :] |= labels[1:, :] != labels[:-1, :]
    crumbs = 0
    for c in np.unique(labels):
        n, _, stats, _ = cv2.connectedComponentsWithStats((labels == c).astype(np.uint8), connectivity=4)
        crumbs += int((stats[1:, cv2.CC_STAT_AREA] < min_area).sum())
    return float(diff.mean()), crumbs / (labels.size / 1e6)


def palette_distance(ref, other) -> float:
    """Referans paletin her rengine en yakın diğer palet rengi; referans piksel payı ağırlıklı ΔE00."""
    a, b = ref.palette_lab.astype(np.float64), other.palette_lab.astype(np.float64)
    de = deltaE_ciede2000(np.repeat(a, len(b), 0), np.tile(b, (len(a), 1))).reshape(len(a), len(b))
    w = ref.counts / ref.counts.sum()
    return float((de.min(axis=1) * w).sum())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args(argv)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    sources = sorted((SYNTHETIC_DIR / "kaynak").glob("*.jpg"))[: args.limit]
    syn = {r["kaynak_id"]: r for r in read_csv_rows(SYNTHETIC_DIR / "synthetic_index.csv")
           if r["senaryo"] == "tam" and r["zorluk"] == "kolay"}
    rows, stab = [], []
    for i, path in enumerate(sources, 1):
        sid = path.stem
        img, _ = resize_max_side(read_image(path), SIDE)
        auto = auto_sigma(img.shape)
        ref = None
        for name, sigma in (("yok", 0.0), ("otomatik", auto), ("3px", 3.0)):
            flt = lowpass(img, sigma)
            q = quantize(flt, diagnostics=(name == "otomatik"))
            de_m, de_95 = fidelity(img, q.quantized)
            border, crumbs = cleanliness(q.labels)
            rec = {"kaynak_id": sid, "suzgec": name, "sigma": round(sigma, 2), "k": q.k,
                   "k_birlestirme_oncesi": q.info.get("k_birlestirme_oncesi", q.k),
                   "de00_ort": round(de_m, 2), "de00_p95": round(de_95, 2),
                   "sinir_orani": round(border, 4), "kirinti_mp": round(crumbs, 1)}
            if name == "otomatik":
                rec["k_dirsek"] = q.info["tani"]["dirsek"]
                rec["k_silhouette"] = q.info["tani"]["silhouette_en_iyi"]
                px, py = estimate_period(flt)
                rec["periyot_x"] = None if px is None else round(px, 1)
                rec["periyot_y"] = None if py is None else round(py, 1)
                ref = q
            rows.append(rec)
        # Kararlılık: sentetik tam (kolay) → doğru köşelerle düzelt → aynı yol
        r = syn.get(sid)
        if r is not None and ref is not None:
            simg = read_image(SYNTHETIC_DIR / r["dosya"])
            gt = np.float32([[float(r[f"x{k}"]), float(r[f"y{k}"])] for k in range(1, 5)])
            H = cv2.getPerspectiveTransform(gt, body_corners(img.shape[1], img.shape[0]))
            flat = cv2.warpPerspective(simg, H, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR,
                                       borderMode=cv2.BORDER_REPLICATE)
            q2 = quantize(lowpass(flat, auto), diagnostics=False)
            a, _ = resize_max_side(ref.quantized, DE_SIDE)
            b = cv2.resize(q2.quantized, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST)
            pix = deltaE_ciede2000(to_lab_float(a).reshape(-1, 3), to_lab_float(b).reshape(-1, 3))
            stab.append({"kaynak_id": sid, "k_kaynak": ref.k, "k_sentetik": q2.k,
                         "k_fark": q2.k - ref.k, "palet_de00": round(palette_distance(ref, q2), 2),
                         "piksel_de00_ort": round(float(pix.mean()), 2),
                         "fotometrik": r["fotometrik"]})
        print(f"  {i}/{len(sources)} {sid}", flush=True)

    write_csv_rows(EVAL_DIR / "kuantalama_suzgec.csv", rows, list(dict.fromkeys(k for r in rows for k in r)))
    write_csv_rows(EVAL_DIR / "kuantalama_kararlilik.csv", stab, list(dict.fromkeys(k for r in stab for k in r)))

    def med(vals):
        v = [x for x in vals if x is not None]
        return round(float(np.median(v)), 3) if v else None

    summary: dict = {"suzgec": {}}
    for name in ("yok", "otomatik", "3px"):
        g = [r for r in rows if r["suzgec"] == name]
        summary["suzgec"][name] = {k: med([r[k] for r in g]) for k in
                                   ("k", "de00_ort", "de00_p95", "sinir_orani", "kirinti_mp")}
    auto_rows = [r for r in rows if r["suzgec"] == "otomatik"]
    summary["k_dagilimi"] = {
        "otomatik": dict(sorted(Counter(r["k"] for r in auto_rows).items())),
        "dirsek": dict(sorted(Counter(r["k_dirsek"] for r in auto_rows).items())),
        "silhouette": dict(sorted(Counter(r["k_silhouette"] for r in auto_rows).items()))}
    summary["periyot"] = {
        "x_bulunan": sum(r["periyot_x"] is not None for r in auto_rows),
        "y_bulunan": sum(r["periyot_y"] is not None for r in auto_rows), "n": len(auto_rows),
        "x_medyan_px": med([r["periyot_x"] for r in auto_rows]),
        "y_medyan_px": med([r["periyot_y"] for r in auto_rows])}
    summary["kararlilik"] = {"n": len(stab), "k_ayni_oran": round(float(np.mean([s["k_fark"] == 0 for s in stab])), 3)
                             if stab else None,
                             "k_fark_mutlak_medyan": med([abs(s["k_fark"]) for s in stab]),
                             "palet_de00_medyan": med([s["palet_de00"] for s in stab]),
                             "piksel_de00_medyan": med([s["piksel_de00_ort"] for s in stab])}
    (EVAL_DIR / "ozet_kuantalama.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
