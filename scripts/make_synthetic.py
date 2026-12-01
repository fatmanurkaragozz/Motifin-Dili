#!/usr/bin/env python3
"""Frontal kilimlerden sentetik veri üretir (plan Adım 5, kararlar K-013, K-014).

Girdi: `kilim_dataset/annotations/corners_frontal.csv` (mark_corners.py ile doğrulanmış köşeler).
Her kilim köşelerinden düzleştirilir (`synthetic/kaynak/<id>.jpg`, saçaksız gövde). Sonra:

- Görsel başına 5 senaryo: tam (kolay), tam (orta), kismi_kenar, orta, zor_arka_plan.
- Çoklu sahne: aynı duvarda 2-3 kilim, müze etiketi benzeri plakalar.

Doğru cevap:
- `synthetic/synthetic_index.csv`: H (kaynak gövde → sentetik), köşeler, görünür köşe bayrakları,
  görünen kenarlar, arka plan, saçak, fotometrik ayarlar, tohum.
- `synthetic/coklu_index.csv`: sahne başına her kilim için köşeler ve kutu.

Aynı tohumla aynı çıktı üretilir. Var olan indeks varsa `--force` olmadan çalışmaz.
Commons'tan türetilen sentetikler CC BY-SA uyarlamasıdır; `kaynak_id` atıf için tutulur.

Kullanım:
    python scripts/make_synthetic.py
    python scripts/make_synthetic.py --limit 5 --multi 3 --out-dir /tmp/deneme
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, METADATA_CSV, OUTPUTS_DIR, SEED, SYNTHETIC_DIR  # noqa: E402
from src.io_utils import (read_csv_rows, read_image, resize_max_side, write_csv_rows,  # noqa: E402
                          write_image)
from src.perspective import rectify  # noqa: E402
from src.synthetic import (EASY_BACKGROUNDS, HARD_BACKGROUNDS, STRENGTH, add_fringe,  # noqa: E402
                           body_corners, composite, item_rng, make_background, photometric,
                           project, sample_full_view, sample_window_view, visibility)

SCENARIOS = [("tam", "kolay"), ("tam", "orta"), ("kismi_kenar", "orta"), ("orta", "orta"),
             ("zor_arka_plan", "zor")]
SOURCE_MAX_SIDE = 1600
MULTI_CANVAS = (2200, 1400)
H_COLS = [f"h{i}{j}" for i in range(1, 4) for j in range(1, 4)]
XY_COLS = ["x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4"]
INDEX_COLUMNS = (["id", "dosya", "kaynak_id", "kilim_grubu", "kaynak_lisans", "senaryo", "zorluk",
                  "seed", "arka_plan", "sacak", "genislik", "yukseklik", "kaynak_genislik",
                  "kaynak_yukseklik"] + H_COLS + XY_COLS
                 + ["kose_gorunur", "gorunen_kenarlar", "fotometrik"])
MULTI_COLUMNS = (["sahne_id", "dosya", "kilim_sayisi", "kilim_no", "kaynak_id", "kilim_grubu",
                  "seed", "genislik", "yukseklik"] + XY_COLS
                 + ["bbox_x", "bbox_y", "bbox_w", "bbox_h", "sacak", "etiket_plakasi"])


def h_fields(H: np.ndarray) -> dict:
    H = H / H[2, 2]
    return {c: f"{v:.8g}" for c, v in zip(H_COLS, H.ravel())}


def xy_fields(pts: np.ndarray) -> dict:
    return {c: round(float(v), 2) for c, v in zip(XY_COLS, pts.ravel())}


def translate(dx: float, dy: float) -> np.ndarray:
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], np.float64)


def with_fringe(rng: np.random.Generator, src: np.ndarray, H: np.ndarray, p: float
                ) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
    """Olasılık p ile saçak ekler; H'yi genişletilmiş görsele göre kaydırır."""
    if rng.random() < p:
        ext, alpha, (ox, oy) = add_fringe(rng, src)
        return ext, alpha, H @ translate(-ox, -oy), True
    return src, np.ones(src.shape[:2], np.float32), H, False


def load_sources(corners_csv: Path, only: set[str], limit: int | None, out_dir: Path
                 ) -> list[dict]:
    meta = {r["id"]: r for r in read_csv_rows(METADATA_CSV)}
    rows = [r for r in read_csv_rows(corners_csv) if r["durum"] in ("tamam", "tum_kare")]
    # Lisansı belirsiz (satıcı) görseller sentetiğe kaynak olamaz: sentetik set yayımlanacak.
    unlicensed = [r["id"] for r in rows if meta.get(r["id"], {}).get("lisans", "belirsiz") == "belirsiz"]
    if unlicensed:
        print(f"Lisansı belirsiz {len(unlicensed)} görsel kaynak dışı bırakıldı: {', '.join(unlicensed)}")
    rows = [r for r in rows if r["id"] not in unlicensed]
    if only:
        rows = [r for r in rows if r["id"] in only]
    rows = rows[:limit] if limit else rows
    sources = []
    for r in rows:
        image = read_image(DATASET_DIR / r["dosya"])
        corners = np.float32([[float(r[f"x{k}"]), float(r[f"y{k}"])] for k in range(1, 5)])
        flat, _ = rectify(image, corners)
        flat, _ = resize_max_side(flat, SOURCE_MAX_SIDE)
        write_image(out_dir / "kaynak" / f"{r['id']}.jpg", flat)
        m = meta.get(r["id"], {})
        sources.append({"id": r["id"], "img": flat, "grup": m.get("kilim_grubu", r["id"]),
                        "lisans": m.get("lisans", "")})
    return sources


def generate_single(src: dict, other: dict, scenario: str, difficulty: str, n: int,
                    out_dir: Path) -> dict:
    rng, seed = item_rng(SEED, src["id"], scenario, n)
    img = src["img"]
    hk, wk = img.shape[:2]
    if scenario in ("tam", "zor_arka_plan"):
        portrait = (hk > wk) == (rng.random() < 0.8)
        W, Hc = (1200, 1600) if portrait else (1600, 1200)
        H = sample_full_view(rng, (wk, hk), (W, Hc), difficulty)
    else:
        aspect = 4 / 3 if rng.random() < 0.5 else 3 / 4
        quad, _ = sample_window_view(rng, (wk, hk), aspect, scenario)
        span = max(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[3] - quad[0]))
        long = int(np.clip(span * 1.1, 900, 1600))
        W, Hc = (long, round(long / aspect)) if aspect > 1 else (round(long * aspect), long)
        H = cv2.getPerspectiveTransform(quad, body_corners(W, Hc)).astype(np.float64)
    bg_kind = str(rng.choice(HARD_BACKGROUNDS if scenario == "zor_arka_plan" else EASY_BACKGROUNDS))
    bg = make_background(rng, (W, Hc), bg_kind, kilim=img, other=other["img"])
    ext, alpha, H_ext, fringe = with_fringe(rng, img, H, 0.0 if scenario == "orta" else 0.6)
    out = composite(bg, ext, alpha, H_ext, rng, shadow=rng.random() < 0.5)
    out, ph = photometric(out, rng, STRENGTH[difficulty])

    sid = f"syn_{src['id']}_{n}_{scenario}"
    rel = f"{scenario}/{sid}.jpg"
    write_image(out_dir / rel, out)
    flags, edges = visibility(H, (wk, hk), (W, Hc))
    corners, _ = project(H, body_corners(wk, hk))
    return {"id": sid, "dosya": rel, "kaynak_id": src["id"], "kilim_grubu": src["grup"],
            "kaynak_lisans": src["lisans"], "senaryo": scenario, "zorluk": difficulty,
            "seed": seed, "arka_plan": bg_kind, "sacak": int(fringe), "genislik": W,
            "yukseklik": Hc, "kaynak_genislik": wk, "kaynak_yukseklik": hk, **h_fields(H),
            **xy_fields(corners), "kose_gorunur": flags, "gorunen_kenarlar": ";".join(edges),
            "fotometrik": ph.short()}


def generate_multi(scene_no: int, picks: list[dict], out_dir: Path) -> list[dict]:
    rng, seed = item_rng(SEED, "coklu", scene_no)
    W, Hc = MULTI_CANVAS
    canvas = body_corners(W, Hc)
    for _ in range(300):
        heights = rng.uniform(0.42, 0.70, len(picks)) * Hc
        widths = np.array([h * p["img"].shape[1] / p["img"].shape[0] for h, p in zip(heights, picks)])
        gaps = rng.uniform(0.03, 0.08, len(picks) + 1) * W
        total = widths.sum() + gaps.sum()
        if total > 0.97 * W:
            f = 0.97 * W / total
            heights, widths, gaps = heights * f, widths * f, gaps * f
            total *= f
        x = (W - total) / 2 + gaps[0]
        top = rng.uniform(0.10, 0.22) * Hc
        walls = []
        for h, w, g in zip(heights, widths, gaps[1:]):
            y = top + rng.uniform(-0.03, 0.03) * Hc
            rect = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
            c = rect.mean(axis=0)
            t = np.deg2rad(rng.uniform(-2, 2))
            r = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]], np.float32)
            walls.append(((rect - c) @ r.T + c).astype(np.float32))
            x += w + g
        cam = canvas + rng.uniform(-1, 1, (4, 2)) * rng.uniform(0, 0.08) * Hc
        G = cv2.getPerspectiveTransform(canvas, cam.astype(np.float32)).astype(np.float64)
        Hs = [G @ cv2.getPerspectiveTransform(body_corners(p["img"].shape[1], p["img"].shape[0]), q)
              for p, q in zip(picks, walls)]
        projected = [project(H, body_corners(p["img"].shape[1], p["img"].shape[0]))[0]
                     for H, p in zip(Hs, picks)]
        m = 0.01 * W
        if all(((q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < Hc - m)).all()
               for q in projected):
            break
    else:
        raise RuntimeError("çoklu sahne yerleşimi bulunamadı")

    bg_kind = str(rng.choice(["duvar", "duz", "beton"]))
    out = make_background(rng, (W, Hc), bg_kind)
    labels = []
    for wall in walls:  # müze etiketi: kilimin altında küçük açık renkli plaka
        has = rng.random() < 0.6
        labels.append(int(has))
        if not has:
            continue
        cx, by = wall[:, 0].mean(), wall[:, 1].max()
        lw, lh = rng.uniform(0.04, 0.07) * W, rng.uniform(0.02, 0.03) * Hc
        ly = by + rng.uniform(0.02, 0.05) * Hc
        plate = np.float32([[cx - lw / 2, ly], [cx + lw / 2, ly], [cx + lw / 2, ly + lh],
                            [cx - lw / 2, ly + lh]])
        pts, _ = project(G, plate)
        cv2.fillConvexPoly(out, pts.astype(np.int32), tuple(float(v) for v in rng.uniform(190, 240, 3)))
    rows, fringes = [], []
    for H, p in zip(Hs, picks):
        ext, alpha, H_ext, fringe = with_fringe(rng, p["img"], H, 0.6)
        fringes.append(int(fringe))
        out = composite(out, ext, alpha, H_ext, rng, shadow=rng.random() < 0.6)
    out, _ = photometric(out, rng, STRENGTH["orta"])
    sid = f"coklu_{scene_no:03d}"
    rel = f"coklu/{sid}.jpg"
    write_image(out_dir / rel, out)
    for k, (q, p) in enumerate(zip(projected, picks), 1):
        x0, y0 = np.floor(q.min(axis=0))
        x1, y1 = np.ceil(q.max(axis=0))
        rows.append({"sahne_id": sid, "dosya": rel, "kilim_sayisi": len(picks), "kilim_no": k,
                     "kaynak_id": p["id"], "kilim_grubu": p["grup"], "seed": seed, "genislik": W,
                     "yukseklik": Hc, **xy_fields(q), "bbox_x": int(x0), "bbox_y": int(y0),
                     "bbox_w": int(x1 - x0), "bbox_h": int(y1 - y0), "sacak": fringes[k - 1],
                     "etiket_plakasi": labels[k - 1]})
    return rows


def contact_sheet(out_dir: Path, rows: list[dict], multi: list[dict], path: Path) -> None:
    """Her senaryodan örnekler, doğru cevap dörtgeni yeşil çizilmiş."""
    tiles = []
    by_scn: dict[str, list[dict]] = {}
    for r in rows:
        by_scn.setdefault(r["senaryo"], []).append(r)
    picks = [r for scn in by_scn.values() for r in scn[:: max(1, len(scn) // 5)][:5]]
    for r in picks:
        img = read_image(out_dir / r["dosya"])
        q = np.float32([[r[f"x{k}"], r[f"y{k}"]] for k in range(1, 5)])
        cv2.polylines(img, [q.astype(np.int32)], True, (0, 255, 0), 4, cv2.LINE_AA)
        tiles.append((img, f"{r['senaryo']} {r['arka_plan']} {r['kose_gorunur']}"))
    for sid in sorted({m["sahne_id"] for m in multi})[:5]:
        mrows = [m for m in multi if m["sahne_id"] == sid]
        img = read_image(out_dir / mrows[0]["dosya"])
        for m in mrows:
            q = np.float32([[m[f"x{k}"], m[f"y{k}"]] for k in range(1, 5)])
            cv2.polylines(img, [q.astype(np.int32)], True, (0, 255, 0), 5, cv2.LINE_AA)
        tiles.append((img, f"coklu {len(mrows)} kilim"))
    cells = []
    for img, label in tiles:
        small, _ = resize_max_side(img, 360)
        cell = np.full((390, 360, 3), 30, np.uint8)
        cell[:small.shape[0], :small.shape[1]] = small
        cv2.putText(cell, label, (5, 382), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1,
                    cv2.LINE_AA)
        cells.append(cell)
    while len(cells) % 5:
        cells.append(np.full((390, 360, 3), 30, np.uint8))
    sheet = np.vstack([np.hstack(cells[i:i + 5]) for i in range(0, len(cells), 5)])
    write_image(path, sheet)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Frontal kilimlerden sentetik veri üretir.")
    p.add_argument("--corners", type=Path, default=DATASET_DIR / "annotations" / "corners_frontal.csv")
    p.add_argument("--out-dir", type=Path, default=SYNTHETIC_DIR)
    p.add_argument("--only", default="", help="Yalnızca bu kaynak id'leri (virgülle)")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--multi", type=int, default=25, help="Çoklu sahne sayısı")
    p.add_argument("--force", action="store_true", help="Var olan sentetik indeksin üzerine yaz")
    args = p.parse_args(argv)

    index_path = args.out_dir / "synthetic_index.csv"
    if index_path.exists() and not args.force:
        print(f"{index_path} zaten var. Yeniden üretmek için --force ver.")
        return 1
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    sources = load_sources(args.corners, only, args.limit, args.out_dir)
    print(f"Kaynak kilim: {len(sources)} (düzleştirildi → {args.out_dir / 'kaynak'})", flush=True)
    if len(sources) < 2:
        print("En az 2 kaynak gerekli (desenli zemin ve çoklu sahne için).")
        return 1

    rows = []
    for i, src in enumerate(sources):
        rng, _ = item_rng(SEED, "diger", src["id"])
        others = [s for s in sources if s["grup"] != src["grup"]] or sources
        other = others[rng.integers(len(others))]
        for n, (scenario, difficulty) in enumerate(SCENARIOS, 1):
            rows.append(generate_single(src, other, scenario, difficulty, n, args.out_dir))
        print(f"  [{i + 1}/{len(sources)}] {src['id']}: {len(SCENARIOS)} görsel", flush=True)

    multi_rows = []
    for k in range(1, args.multi + 1):
        rng, _ = item_rng(SEED, "coklu_secim", k)
        count = 2 if rng.random() < 0.5 else 3
        pool = list(range(len(sources)))
        rng.shuffle(pool)
        picks, groups = [], set()
        for j in pool:  # aynı kilim grubundan iki kilim aynı sahneye girmesin
            if sources[j]["grup"] not in groups:
                picks.append(sources[j])
                groups.add(sources[j]["grup"])
            if len(picks) == count:
                break
        multi_rows += generate_multi(k, picks, args.out_dir)
    if args.multi:
        print(f"  çoklu sahne: {args.multi}", flush=True)

    write_csv_rows(index_path, rows, INDEX_COLUMNS)
    write_csv_rows(args.out_dir / "coklu_index.csv", multi_rows, MULTI_COLUMNS)
    sheet = (OUTPUTS_DIR if args.out_dir == SYNTHETIC_DIR else args.out_dir) / "sentetik_kontrol.jpg"
    contact_sheet(args.out_dir, rows, multi_rows, sheet)
    print(f"Yazıldı: {len(rows)} tekli + {args.multi} çoklu sahne\n  {index_path}\n"
          f"  {args.out_dir / 'coklu_index.csv'}\n  kontrol sayfası: {sheet}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
