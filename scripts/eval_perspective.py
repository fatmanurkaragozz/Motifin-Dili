#!/usr/bin/env python3
"""Perspektif düzeltme ve sahne ayrıştırma ölçümü (plan Adım 6, kararlar K-013, K-014).

Üç bölüm:
1. Sentetik tekli (synthetic_index.csv):
   - Mod seçimi: 4 köşe görünüyorsa Mod A beklenir, görünmüyorsa Mod C.
   - Mod A: köşe hatası (px ve köşegenin yüzdesi); düzeltilmiş görüntünün kaynakla SSIM/PSNR'ı.
     Doğru köşelerle düzeltmenin SSIM'i üst sınır olarak verilir (fotometrik bozulma yüzünden <1).
   - Mod C: dokuma ekseni açı hatası (derece), görüntü merkezinde doğru homografiden.
2. Çoklu sahne (coklu_index.csv): bulunan kilim sayısı, IoU, eşleşen kilimlerde köşe hatası.
3. Gerçek fotoğraflar (annotations/corners_*.csv): köşe hatası. Köşesi görüntü sınırında olan
   (kadraj dışı) gerçek görseller ayrı gruptur; onlarda Mod A beklenmez.

Çıktılar: outputs/eval/perspektif_{sentetik,coklu,gercek}<ek>.csv ve ozet<ek>.json.

Kullanım:
    python scripts/eval_perspective.py                 # yalnız maske
    python scripts/eval_perspective.py --grabcut       # maske + GrabCut adayı
    python scripts/eval_perspective.py --limit 20      # hızlı deneme
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, OUTPUTS_DIR, SYNTHETIC_DIR  # noqa: E402
from src.io_utils import read_csv_rows, read_image, resize_max_side, write_csv_rows  # noqa: E402
from src.perspective import estimate_rotation, find_corners  # noqa: E402
from src.scene import find_kilims  # noqa: E402
from src.synthetic import body_corners  # noqa: E402

EVAL_DIR = OUTPUTS_DIR / "eval"
SUCCESS_PX = 10.0       # plan: köşe hatası < 10 px başarı
SUCCESS_PCT = 1.0       # çözünürlükten bağımsız ölçüt: köşegenin %1'i
BORDER_TOL = 4          # gerçek doğru cevapta "görüntü sınırında" sayılan uzaklık (px)


def match_cyclic(pred: np.ndarray, gt: np.ndarray) -> np.ndarray:
    """Tahmini köşeleri doğru cevapla en iyi eşleşen döngüsel sıraya getirir."""
    best = min(range(4), key=lambda k: np.linalg.norm(np.roll(pred, -k, axis=0) - gt, axis=1).mean())
    return np.roll(pred, -best, axis=0)


def corner_err(pred: np.ndarray, gt: np.ndarray, shape: tuple[int, int]) -> tuple[float, float]:
    px = float(np.linalg.norm(match_cyclic(pred, gt) - gt, axis=1).mean())
    return px, 100 * px / float(np.hypot(*shape[:2]))


def warp_to(image: np.ndarray, quad: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    H = cv2.getPerspectiveTransform(quad.astype(np.float32), body_corners(*size))
    return cv2.warpPerspective(image, H, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def similarity(a: np.ndarray, b: np.ndarray, side: int = 512) -> tuple[float, float]:
    """Gri tonda SSIM ve PSNR (uzun kenar `side` px'e küçültülerek)."""
    a, _ = resize_max_side(a, side)
    b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    ga, gb = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) for x in (a, b))
    return (float(structural_similarity(ga, gb, data_range=255)),
            float(peak_signal_noise_ratio(ga, gb, data_range=255)))


def axis_angle(H: np.ndarray, W: int, Hc: int) -> float:
    """Doğru homografiye göre görüntü merkezindeki dokuma ekseni açısı ([-45, 45) derece)."""
    p = np.linalg.inv(H) @ np.array([W / 2, Hc / 2, 1.0])
    p /= p[2]
    a, b = H @ p, H @ (p + [1, 0, 0])
    a, b = a / a[2], b / b[2]
    g = np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
    return float(((g + 45) % 90) - 45)


def angle_diff(a: float, b: float) -> float:
    return float(abs(((a - b) + 45) % 90 - 45))


def h_matrix(r: dict) -> np.ndarray:
    return np.array([float(r[f"h{i}{j}"]) for i in range(1, 4) for j in range(1, 4)]).reshape(3, 3)


def quad_of(r: dict) -> np.ndarray:
    return np.float32([[float(r[f"x{k}"]), float(r[f"y{k}"])] for k in range(1, 5)])


# --- 1. Sentetik tekli -----------------------------------------------------------------
def eval_synthetic(rows: list[dict], grabcut: bool, refine: str) -> list[dict]:
    kaynak_cache: dict[str, np.ndarray] = {}
    out = []
    for i, r in enumerate(rows, 1):
        img = read_image(SYNTHETIC_DIR / r["dosya"])
        t0 = time.perf_counter()
        res = find_corners(img, use_grabcut=grabcut, refine=refine)
        mode = "A" if res.corners is not None else "C"
        angle = conf = None
        if mode == "C":
            angle, conf = estimate_rotation(img)
        dt = time.perf_counter() - t0
        visible = r["kose_gorunur"] == "1111"
        rec = {"id": r["id"], "senaryo": r["senaryo"], "zorluk": r["zorluk"],
               "arka_plan": r["arka_plan"], "sacak": r["sacak"], "beklenen_mod": "A" if visible else "C",
               "mod": mode, "mod_dogru": int((mode == "A") == visible), "yontem": res.method,
               "skor": round(res.score, 2), "neden": res.reason, "sure_s": round(dt, 3)}
        W, Hc = int(r["genislik"]), int(r["yukseklik"])
        H = h_matrix(r)
        if visible:
            gt = quad_of(r)
            ks = r["kaynak_id"]
            if ks not in kaynak_cache:
                kaynak_cache[ks] = read_image(SYNTHETIC_DIR / "kaynak" / f"{ks}.jpg")
            src = kaynak_cache[ks]
            size = (src.shape[1], src.shape[0])
            gt_warp = warp_to(img, gt, size)
            rec["ssim_ust_sinir"], rec["psnr_ust_sinir"] = (round(v, 4) for v in similarity(gt_warp, src))
            rec["ssim_128_ust_sinir"] = round(similarity(gt_warp, src, 128)[0], 4)
            if mode == "A":
                px, pct = corner_err(res.corners, gt, img.shape)
                rec["kose_hatasi_px"], rec["kose_hatasi_yuzde"] = round(px, 2), round(pct, 3)
                pred = match_cyclic(res.corners, gt)
                warped = warp_to(img, pred, size)
                rec["ssim"], rec["psnr"] = (round(v, 4) for v in similarity(warped, src))
                rec["ssim_128"] = round(similarity(warped, src, 128)[0], 4)
        if mode == "C" or not visible:
            if angle is None:
                angle, conf = estimate_rotation(img)
            rec["aci_hatasi"] = round(angle_diff(angle, axis_angle(H, W, Hc)), 2)
            rec["aci_guven"] = round(conf, 2)
        out.append(rec)
        if i % 25 == 0:
            print(f"  sentetik {i}/{len(rows)}", flush=True)
    return out


# --- 2. Çoklu sahne ------------------------------------------------------------------------
def poly_mask(quad: np.ndarray, shape: tuple[int, int], scale: float) -> np.ndarray:
    m = np.zeros(shape, np.uint8)
    cv2.fillConvexPoly(m, (quad * scale).astype(np.int32), 1)
    return m


def eval_multi(rows: list[dict]) -> list[dict]:
    scenes: dict[str, list[dict]] = {}
    for r in rows:
        scenes.setdefault(r["sahne_id"], []).append(r)
    out = []
    for sid, gts in scenes.items():
        img = read_image(SYNTHETIC_DIR / gts[0]["dosya"])
        regions = find_kilims(img)
        s = 600 / max(img.shape[:2])
        shape = (int(img.shape[0] * s) + 1, int(img.shape[1] * s) + 1)
        gm = [poly_mask(quad_of(g), shape, s) for g in gts]
        pm = [poly_mask(rg.corners, shape, s) for rg in regions]
        iou = np.zeros((len(gm), len(pm)))
        for a, g in enumerate(gm):
            for b, p in enumerate(pm):
                inter, union = np.logical_and(g, p).sum(), np.logical_or(g, p).sum()
                iou[a, b] = inter / union if union else 0
        ga, pb = linear_sum_assignment(-iou) if len(pm) else ([], [])
        matched = [(a, b) for a, b in zip(ga, pb) if iou[a, b] >= 0.5]
        for a, g in enumerate(gts):
            m = next((b for x, b in matched if x == a), None)
            rec = {"sahne_id": sid, "kilim_no": g["kilim_no"], "gercek_sayi": len(gts),
                   "bulunan_sayi": len(regions), "sayi_dogru": int(len(gts) == len(regions)),
                   "eslesti": int(m is not None), "iou": round(float(iou[a, m]), 3) if m is not None
                   else (round(float(iou[a].max()), 3) if len(pm) else 0.0)}
            if m is not None:
                px, pct = corner_err(regions[m].corners, quad_of(g), img.shape)
                rec["kose_hatasi_px"], rec["kose_hatasi_yuzde"] = round(px, 2), round(pct, 3)
            out.append(rec)
    return out


# --- 3. Gerçek fotoğraflar ------------------------------------------------------------------
def eval_real(grabcut: bool, refine: str) -> list[dict]:
    out = []
    for tur in ("frontal", "oblique"):
        path = DATASET_DIR / "annotations" / f"corners_{tur}.csv"
        if not path.exists():
            continue
        for r in read_csv_rows(path):
            if r["durum"] not in ("tamam", "tum_kare"):
                continue
            img = read_image(DATASET_DIR / r["dosya"])
            h, w = img.shape[:2]
            gt = quad_of(r)
            in_frame = bool(((gt[:, 0] > BORDER_TOL) & (gt[:, 1] > BORDER_TOL) &
                             (gt[:, 0] < w - 1 - BORDER_TOL) & (gt[:, 1] < h - 1 - BORDER_TOL)).all())
            t0 = time.perf_counter()
            res = find_corners(img, use_grabcut=grabcut, refine=refine)
            rec = {"id": r["id"], "tur": tur, "kaynak": "satici" if r["id"].startswith("elle_") else "commons",
                   # Öneri aynen kabul edildiyse doğru cevap ham maske yönteminin çıktısıdır (yanlılık).
                   "oneri_kabul": int(float(r.get("oneri_hatasi_px") or 0) < 1.0),
                   "koseler_kadrajda": int(in_frame), "mod": "A" if res.corners is not None else "C",
                   "yontem": res.method, "skor": round(res.score, 2), "neden": res.reason,
                   "sure_s": round(time.perf_counter() - t0, 3)}
            if res.corners is not None:
                rec.update({f"t{c}{k}": round(float(v), 1) for k, (x, y) in enumerate(res.corners, 1)
                            for c, v in (("x", x), ("y", y))})
            if res.corners is not None and in_frame:
                px, pct = corner_err(res.corners, gt, img.shape)
                rec["kose_hatasi_px"], rec["kose_hatasi_yuzde"] = round(px, 2), round(pct, 3)
            out.append(rec)
    return out


# --- Özet ------------------------------------------------------------------------------------
def _stats(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    v = np.array(vals, float)
    return {"n": int(len(v)), "medyan": round(float(np.median(v)), 3), "ortalama": round(float(v.mean()), 3),
            "p90": round(float(np.percentile(v, 90)), 3)}


def summarize(syn: list[dict], multi: list[dict], real: list[dict]) -> dict:
    s: dict = {"sentetik": {}, "coklu": {}, "gercek": {}}
    for scn in sorted({r["senaryo"] for r in syn}):
        rows = [r for r in syn if r["senaryo"] == scn]
        a = [r for r in rows if r["mod"] == "A" and "kose_hatasi_px" in r]
        d = {"n": len(rows), "mod_dogruluk": round(np.mean([r["mod_dogru"] for r in rows]), 3),
             "kose_hatasi_px": _stats([r["kose_hatasi_px"] for r in a]),
             "basari_10px": round(sum(r["kose_hatasi_px"] < SUCCESS_PX for r in a) / len(rows), 3),
             "basari_yuzde1": round(sum(r["kose_hatasi_yuzde"] < SUCCESS_PCT for r in a) / len(rows), 3),
             "ssim": _stats([r["ssim"] for r in a]),
             "ssim_ust_sinir": _stats([r["ssim_ust_sinir"] for r in rows if "ssim_ust_sinir" in r]),
             "ssim_128": _stats([r["ssim_128"] for r in a if "ssim_128" in r]),
             "ssim_128_ust_sinir": _stats([r["ssim_128_ust_sinir"] for r in rows if "ssim_128_ust_sinir" in r]),
             "aci_hatasi": _stats([r["aci_hatasi"] for r in rows if "aci_hatasi" in r])}
        s["sentetik"][scn] = d
    for key in ("arka_plan", "sacak"):
        s["sentetik"][f"tam_ve_zor__{key}"] = {
            v: {"n": len(g), "basari_10px": round(sum(r.get("kose_hatasi_px", 1e9) < SUCCESS_PX for r in g) / len(g), 3),
                "kose_hatasi_px": _stats([r["kose_hatasi_px"] for r in g if "kose_hatasi_px" in r])}
            for v in sorted({r[key] for r in syn if r["beklenen_mod"] == "A"})
            for g in [[r for r in syn if r["beklenen_mod"] == "A" and r[key] == v]]}
    scenes = {r["sahne_id"]: r for r in multi}
    s["coklu"] = {} if not multi else {"sahne": len(scenes), "sayi_dogruluk": round(np.mean([r["sayi_dogru"] for r in scenes.values()]), 3),
                  "kilim": len(multi), "eslesme_orani": round(np.mean([r["eslesti"] for r in multi]), 3),
                  "iou": _stats([r["iou"] for r in multi if r["eslesti"]]),
                  "kose_hatasi_px": _stats([r["kose_hatasi_px"] for r in multi if "kose_hatasi_px" in r])}
    for grp, f in (("frontal_commons", lambda r: r["tur"] == "frontal"),
                   ("oblique_kadrajda", lambda r: r["tur"] == "oblique" and r["koseler_kadrajda"]),
                   ("oblique_kadraj_disi", lambda r: r["tur"] == "oblique" and not r["koseler_kadrajda"]),
                   # Yöntemden bağımsız doğru cevap: kullanıcının öneriyi düzelttiği görseller
                   ("bagimsiz_kadrajda", lambda r: r["koseler_kadrajda"] and not r["oneri_kabul"]),
                   ("oneri_kabul_kadrajda", lambda r: r["koseler_kadrajda"] and r["oneri_kabul"])):
        rows = [r for r in real if f(r)]
        if not rows:
            continue
        a = [r for r in rows if "kose_hatasi_px" in r]
        s["gercek"][grp] = {"n": len(rows), "mod_A_orani": round(np.mean([r["mod"] == "A" for r in rows]), 3),
                            "kose_hatasi_yuzde": _stats([r["kose_hatasi_yuzde"] for r in a]),
                            "kose_hatasi_px": _stats([r["kose_hatasi_px"] for r in a]),
                            "basari_yuzde1": round(sum(r["kose_hatasi_yuzde"] < SUCCESS_PCT for r in a) / len(rows), 3)}
    return s


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Perspektif ve sahne ayrıştırma ölçümü.")
    p.add_argument("--grabcut", action="store_true", help="GrabCut adayını da kullan")
    p.add_argument("--refine", default="duz_kenar_kontrast", choices=["yok", "her_zaman", "kontrast", "duz_kenar", "duz_kenar_kontrast"],
                   help="Kenar iyileştirme (zemin soyma) kipi")
    p.add_argument("--limit", type=int, default=None, help="Sentetik tekli görsel sınırı (deneme)")
    p.add_argument("--skip", default="", help="Atlanacak bölümler: sentetik,coklu,gercek")
    args = p.parse_args(argv)
    skip = set(args.skip.split(","))
    tag = f"_{args.refine}" + ("_grabcut" if args.grabcut else "")
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    syn = multi = real = []
    if "sentetik" not in skip:
        rows = read_csv_rows(SYNTHETIC_DIR / "synthetic_index.csv")
        syn = eval_synthetic(rows[: args.limit] if args.limit else rows, args.grabcut, args.refine)
        write_csv_rows(EVAL_DIR / f"perspektif_sentetik{tag}.csv", syn, list(dict.fromkeys(k for r in syn for k in r)))
    if "coklu" not in skip:
        multi = eval_multi(read_csv_rows(SYNTHETIC_DIR / "coklu_index.csv"))
        write_csv_rows(EVAL_DIR / f"perspektif_coklu{tag}.csv", multi, list(dict.fromkeys(k for r in multi for k in r)))
    if "gercek" not in skip:
        real = eval_real(args.grabcut, args.refine)
        write_csv_rows(EVAL_DIR / f"perspektif_gercek{tag}.csv", real, list(dict.fromkeys(k for r in real for k in r)))
    summary = summarize(syn, multi, real)
    (EVAL_DIR / f"ozet{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
