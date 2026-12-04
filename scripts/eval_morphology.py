#!/usr/bin/env python3
"""Morfoloji ve yeniden oluşturma ölçümü (plan Adım 8, kararlar K-019).

1. Temizleme yöntemleri (53 temiz kaynak, 1000 px): yok / çoğunluk / açma-kapama (hepsi kırıntı
   emmeyle). Sadakat (CIEDE2000, özgün görüntüye göre), temizlik (sınır pikseli oranı, kırıntı/MP),
   bileşen sayısı, SVG nokta sayısı.
2. Uçtan uca yeniden çizim: kaynak kilim → süzgeç → kuantalama → temizlik → çizim = referans.
   Sentetik "tam" (kolay ve orta) sürüm (a) doğru köşelerle, (b) tahmin edilen köşelerle düzeltilir
   ve aynı hattan geçer. Referansla karşılaştırma: SSIM (gri, 256 px) ve piksel başına ΔE00.
   Taban çizgisi: düzeltilmiş ham görüntünün kaynakla benzerliği (kuantalamasız).

Çıktılar: outputs/eval/morfoloji_{temizlik,yeniden}.csv, ozet_morfoloji.json

Kullanım:
    python scripts/eval_morphology.py [--limit 5]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000
from skimage.metrics import structural_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.eval_quantize import cleanliness, fidelity, lowpass  # noqa: E402
from src.config import OUTPUTS_DIR, SYNTHETIC_DIR  # noqa: E402
from src.frequency import auto_sigma  # noqa: E402
from src.io_utils import read_csv_rows, read_image, resize_max_side, write_csv_rows  # noqa: E402
from src.morphology import auto_params, clean_label_map, extract_components  # noqa: E402
from src.perspective import find_corners  # noqa: E402
from src.quantize import quantize, to_lab_float  # noqa: E402
from src.reconstruct import render_label_map, to_svg  # noqa: E402
from src.synthetic import body_corners  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
SIDE = 1000


def pipeline_render(img: np.ndarray) -> np.ndarray:
    """Süzgeç → kuantalama → çoğunluk temizliği → palet çizimi (işlem hattıyla aynı ayarlar)."""
    q = quantize(lowpass(img, auto_sigma(img.shape)), diagnostics=False)
    return render_label_map(clean_label_map(q.labels, method="cogunluk"), q.palette_bgr)


def compare(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """(SSIM gri 256 px, ortalama ΔE00 200 px)."""
    def gray(x, side):
        x, _ = resize_max_side(x, side)
        return x
    a1, b1 = gray(a, 256), None
    b1 = cv2.resize(b, (a1.shape[1], a1.shape[0]), interpolation=cv2.INTER_AREA)
    ssim = structural_similarity(cv2.cvtColor(a1, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b1, cv2.COLOR_BGR2GRAY),
                                 data_range=255)
    a2 = gray(a, 200)
    b2 = cv2.resize(b, (a2.shape[1], a2.shape[0]), interpolation=cv2.INTER_AREA)
    de = deltaE_ciede2000(to_lab_float(a2).reshape(-1, 3), to_lab_float(b2).reshape(-1, 3))
    return float(ssim), float(de.mean())


def rectify_to(img: np.ndarray, quad: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    H = cv2.getPerspectiveTransform(quad.astype(np.float32), body_corners(*size))
    return cv2.warpPerspective(img, H, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def match_cyclic(pred: np.ndarray, gt: np.ndarray) -> np.ndarray:
    best = min(range(4), key=lambda k: np.linalg.norm(np.roll(pred, -k, axis=0) - gt, axis=1).mean())
    return np.roll(pred, -best, axis=0)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args(argv)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    sources = sorted((SYNTHETIC_DIR / "kaynak").glob("*.jpg"))[: args.limit]
    syn = [r for r in read_csv_rows(SYNTHETIC_DIR / "synthetic_index.csv") if r["senaryo"] == "tam"]
    tmp = Path(tempfile.mkdtemp())
    clean_rows, recon_rows = [], []
    for i, path in enumerate(sources, 1):
        sid = path.stem
        img, _ = resize_max_side(read_image(path), SIDE)
        q = quantize(lowpass(img, auto_sigma(img.shape)), diagnostics=False)
        k, min_area = auto_params(img.shape)
        for method in ("yok", "cogunluk", "acma_kapama"):
            L = clean_label_map(q.labels, k, method=method, min_area=min_area)
            render = render_label_map(L, q.palette_bgr)
            de_m, de_95 = fidelity(img, render)
            border, crumbs = cleanliness(L)
            svg = to_svg(L, q.palette_bgr, tmp / "x.svg")
            clean_rows.append({"kaynak_id": sid, "yontem": method, "de00_ort": round(de_m, 2),
                               "de00_p95": round(de_95, 2), "sinir_orani": round(border, 4),
                               "kirinti_mp": round(crumbs, 1),
                               "bilesen": len(extract_components(L, min_area)),
                               "svg_nokta": svg["nokta"], "svg_kb": round(svg["bayt"] / 1024, 1)})
        ref = render_label_map(clean_label_map(q.labels, k, method="cogunluk", min_area=min_area), q.palette_bgr)
        size = (img.shape[1], img.shape[0])
        for r in (x for x in syn if x["kaynak_id"] == sid):
            simg = read_image(SYNTHETIC_DIR / r["dosya"])
            gt = np.float32([[float(r[f"x{j}"]), float(r[f"y{j}"])] for j in range(1, 5)])
            res = find_corners(simg)
            variants = [("dogru_kose", gt)]
            if res.corners is not None:
                variants.append(("tahmin_kose", match_cyclic(res.corners, gt)))
            for name, quad in variants:
                flat = rectify_to(simg, quad, size)
                ssim_raw, de_raw = compare(img, flat)
                ssim_rec, de_rec = compare(ref, pipeline_render(flat))
                recon_rows.append({"kaynak_id": sid, "zorluk": r["zorluk"], "kose": name,
                                   "ssim_ham": round(ssim_raw, 4), "de00_ham": round(de_raw, 2),
                                   "ssim_yeniden": round(ssim_rec, 4), "de00_yeniden": round(de_rec, 2)})
            if res.corners is None:
                recon_rows.append({"kaynak_id": sid, "zorluk": r["zorluk"], "kose": "tahmin_kose",
                                   "mod_a_yok": 1})
        print(f"  {i}/{len(sources)} {sid}", flush=True)

    write_csv_rows(EVAL_DIR / "morfoloji_temizlik.csv", clean_rows, list(dict.fromkeys(k for r in clean_rows for k in r)))
    write_csv_rows(EVAL_DIR / "morfoloji_yeniden.csv", recon_rows, list(dict.fromkeys(k for r in recon_rows for k in r)))

    def med(rows, key):
        v = [r[key] for r in rows if r.get(key) not in (None, "")]
        return round(float(np.median(v)), 3) if v else None

    summary = {"temizlik": {m: {k: med([r for r in clean_rows if r["yontem"] == m], k)
                                for k in ("de00_ort", "de00_p95", "sinir_orani", "kirinti_mp", "bilesen",
                                          "svg_nokta", "svg_kb")}
                            for m in ("yok", "cogunluk", "acma_kapama")},
               "yeniden": {}}
    for kose in ("dogru_kose", "tahmin_kose"):
        for z in ("kolay", "orta"):
            g = [r for r in recon_rows if r["kose"] == kose and r["zorluk"] == z]
            summary["yeniden"][f"{kose}_{z}"] = {
                "n": len(g), "mod_a_yok": sum(1 for r in g if r.get("mod_a_yok")),
                **{k: med(g, k) for k in ("ssim_ham", "de00_ham", "ssim_yeniden", "de00_yeniden")}}
    (EVAL_DIR / "ozet_morfoloji.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
