#!/usr/bin/env python3
"""Motifin Dili işlem hattı: tek bir kilim fotoğrafını uçtan uca işler.

Her aşamanın ara çıktısı `outputs/<gorsel_id>/` altına kaydedilir. Fotoğrafta birden fazla kilim
bulunursa (sahne ayrıştırma, K-014) her kilim `outputs/<gorsel_id>/k<n>/` altında ayrı işlenir.
Aşamalar `src/` altındaki bağımsız modüllerdir. Bu dosya yalnızca onları sırayla çağırır.

Perspektif aşaması (K-013):
1. Sahne ayrıştırma: birden fazla kilim varsa her biri köşelerinden ayrı düzeltilir.
2. Tek kilim: Mod A (köşe). Bulunamazsa `--interactive` ile elle köşe seçimi, yoksa Mod C (döndürme).
3. `--manual-corners`: doğrudan elle köşe seçimi (seçim önbelleğe yazılır).

Örnek:
    python run_pipeline.py --image kilim_dataset/oblique/x.jpg --id x
    python run_pipeline.py --image ... --id ... --manual-corners --k 6 --steps perspektif,frekans
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

from src import frequency, knowledge, morphology, motifs, perspective, quantize, reconstruct, scene
from src.config import OUTPUTS_DIR, PipelineConfig
from src.io_utils import output_dir, read_image, resize_max_side, save_json, write_image
from src.plots import plot_k_selection

STEPS = ["perspektif", "frekans", "kuantalama", "morfoloji", "motif", "bilgi", "yeniden"]
MULTI_MIN_RATIO = 0.25   # ikinci bir bölge, en büyüğün en az bu oranındaysa ayrı kilim sayılır


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Kilim görselini işlem hattından geçirir.")
    p.add_argument("--image", required=True, type=Path, help="İşlenecek görselin yolu")
    p.add_argument("--id", required=True, help="Görsel kimliği (çıktı klasörünün adı)")
    p.add_argument("--manual-corners", action="store_true",
                   help="Otomatik köşe bulma yerine köşeleri elle seç")
    p.add_argument("--interactive", action="store_true",
                   help="Otomatik köşe bulunamazsa Mod C yerine elle seçim penceresi aç")
    p.add_argument("--single", action="store_true",
                   help="Sahne ayrıştırmayı atla, fotoğrafı tek kilim say")
    p.add_argument("--k", default="auto",
                   help="Renk sayısı: 'auto' (K=12 aşırı bölme + CIEDE2000<8 birleştirme, K-018) ya da tam sayı (birleştirme yok)")
    p.add_argument("--steps", default=",".join(STEPS),
                   help=f"Çalıştırılacak aşamalar, virgülle ayrılmış. Seçenekler: {','.join(STEPS)}")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cfg = PipelineConfig()
    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    unknown = set(steps) - set(STEPS)
    if unknown:
        print(f"Bilinmeyen aşama(lar): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2

    out = output_dir(args.id)
    image = read_image(args.image)
    k = None if args.k == "auto" else int(args.k)

    # Perspektif aşaması bir ya da birden çok "kilim öğesi" üretir; sonraki aşamalar her biri için
    # ayrı çalışır. Perspektif istenmemişse fotoğrafın kendisi tek öğedir.
    if "perspektif" in steps:
        items = _perspective(image, out, args, cfg)
        print(f"[tamam] perspektif: {len(items)} kilim → " + ", ".join(it["mod"] for it in items))
    else:
        items = [{"image": image, "out": out, "mod": "yok"}]

    # Motif ve bilgi aşamaları henüz yer tutucudur (Adım 9-10). Her aşama kendi ön koşulunu
    # denetler; uygulanmamış aşama atlanır, ona bağlı olmayanlar çalışmaya devam eder.
    for it in items:
        proc, _ = resize_max_side(it["image"], cfg.max_side_process)   # bellek/süre sınırı
        state = {"image": proc, "out": it["out"], "cfg": cfg}
        actions = {
            "frekans": lambda: _frequency(state),
            "kuantalama": lambda: _quantize(state, k),
            "morfoloji": lambda: _morphology(state),
            "motif": lambda: _motifs(state),
            "bilgi": lambda: _knowledge(state),
            "yeniden": lambda: _reconstruct(state),
        }
        for step in STEPS[1:]:
            if step not in steps:
                continue
            try:
                actions[step]()
                print(f"[tamam] {step} ({it['out'].name})")
            except NotImplementedError as exc:
                print(f"[atlandı] {step} ({it['out'].name}): {exc}")
            except MissingInput as exc:
                print(f"[atlandı] {step} ({it['out'].name}): {exc}")
    print(f"Çıktı klasörü: {out}")
    return 0


class MissingInput(RuntimeError):
    """Aşamanın ön koşulu (önceki aşamanın çıktısı) yok."""


def _need(state: dict, key: str, step: str) -> None:
    if key not in state:
        raise MissingInput(f"önce '{step}' aşaması çalışmalı")


def _morphology(state: dict) -> None:
    """Çoğunluk filtresi + kırıntı emme; bağlantılı bileşenler."""
    _need(state, "quant", "kuantalama")
    q, out = state["quant"], state["out"]
    kernel, min_area = morphology.auto_params(q.labels.shape)
    clean = morphology.clean_label_map(q.labels, kernel, method="cogunluk", min_area=min_area)
    comps = morphology.extract_components(clean, min_area)
    view = reconstruct.render_label_map(clean, q.palette_bgr).copy()
    big = [c for c in comps if c.area >= 0.001 * clean.size and c.area <= 0.2 * clean.size]
    for c in big:                                        # motif ölçeğindeki bileşenler
        x, y, w, h = c.bbox
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 255, 255), 1)
    write_image(out / "07_bilesenler.png", view)
    per_color = np.bincount([c.label for c in comps], minlength=len(q.palette_bgr))
    save_json(out / "morfoloji.json", {
        "yontem": "cogunluk + kirinti emme", "cekirdek_px": kernel, "en_kucuk_alan_px": min_area,
        "degisen_piksel_orani": round(float((clean != q.labels).mean()), 4),
        "bilesen_sayisi": len(comps), "motif_olcekli_bilesen": len(big),
        "renk_basina_bilesen": per_color.tolist()})
    state["clean_labels"], state["components"] = clean, comps


MOTIF_MODEL = OUTPUTS_DIR / "model" / "motif_knn.joblib"   # K-020: k-NN daha dengeli
MOTIF_MIN_CONF = 0.5


def _motifs(state: dict) -> None:
    """Adaylar → öznitelik → sınıflandırıcı; "motif değil" ve düşük güvenliler atılır, çakışanlar elenir."""
    import joblib

    _need(state, "components", "morfoloji")
    if not MOTIF_MODEL.exists():
        raise MissingInput(f"motif modeli yok ({MOTIF_MODEL.name}); önce scripts/train_motifs.py")
    bundle = joblib.load(MOTIF_MODEL)
    labels, out = state["clean_labels"], state["out"]
    cands = motifs.group_components(state["components"], image_area=labels.size)
    dets = []
    if cands:
        X = np.stack([motifs.box_features(labels, c.bbox) for c in cands])
        for c, (cls, conf) in zip(cands, motifs.predict(bundle["model"], X, MOTIF_MIN_CONF)):
            if cls not in (bundle["negatif"], "diger"):
                dets.append({"sinif": cls, "bbox": tuple(int(v) for v in c.bbox), "guven": round(conf, 3)})
    dets = motifs.nms(dets, 0.3)
    base = reconstruct.render_label_map(labels, state["quant"].palette_bgr)
    write_image(out / "08_motifler.png", reconstruct.overlay_motifs(base, dets))
    save_json(out / "motifler.json", {"model": MOTIF_MODEL.name, "esik": MOTIF_MIN_CONF, "aday": len(cands),
                                      "tespit": [{**d, "bbox": list(d["bbox"])} for d in dets]})
    state["detections"] = dets


def _knowledge(state: dict) -> None:
    """Bulunan her motif için bilgi tabanındaki kaynaklı 'bilinen yorumlar' (bilgi.md)."""
    _need(state, "detections", "motif")
    kb = knowledge.load_knowledge_base()
    found: dict[str, int] = {}
    for d in state["detections"]:
        found[d["sinif"]] = found.get(d["sinif"], 0) + 1
    lines = ["# Bilinen yorumlar", "",
             "Sistem kesin anlam vermez; motif yorumları bölgeye ve dokuyana göre değişir. Aşağıdakiler "
             "kaynaklarda geçen yorumlardır. 'İkincil atıf' işaretli olanların sayfası birincil kaynaktan "
             "doğrulanmamıştır.", ""]
    for cls, n in sorted(found.items(), key=lambda kv: -kv[1]):
        lines += [f"## {kb['motifler'].get(cls, {}).get('adlar', {}).get('tr', cls)} ({n} adet)", "",
                  knowledge.format_interpretations(kb, cls), ""]
    if not found:
        lines.append("Bu kilimde tanınan motif yok.")
    for w in kb["genel_uyarilar"]:
        lines.append(f"> {w['metin']} (kaynak: {knowledge.source_text(kb, w['kaynak'])})")
    (state["out"] / "bilgi.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _reconstruct(state: dict) -> None:
    """Temiz palet haritasından keskin PNG ve SVG."""
    _need(state, "clean_labels", "morfoloji")
    labels, palette, out = state["clean_labels"], state["quant"].palette_bgr, state["out"]
    write_image(out / "09_yeniden.png", reconstruct.render_label_map(labels, palette))
    stats = reconstruct.to_svg(labels, palette, out / "09_yeniden.svg")
    save_json(out / "yeniden.json", {"svg": stats, "boyut": [labels.shape[1], labels.shape[0]]})


def _frequency(state: dict) -> None:
    """Spektrum, Gauss alçak geçiren süzgeç (otomatik σ) ve motif tekrar aralığı."""
    img, out = state["image"], state["out"]
    sigma = frequency.auto_sigma(img.shape)
    f0 = frequency.sigma_to_cutoff(sigma)
    write_image(out / "03_spektrum.png", frequency.spectrum_image(img))
    filtered = frequency.gaussian_lowpass(img, f0)
    write_image(out / "04_filtreli.png", filtered)
    px, py = frequency.estimate_period(filtered)
    save_json(out / "frekans.json", {
        "sigma_px": round(sigma, 2), "kesim_dongu_piksel": round(f0, 4),
        "periyot_x_px": None if px is None else round(px, 1),
        "periyot_y_px": None if py is None else round(py, 1),
        "boyut": [img.shape[1], img.shape[0]]})
    state["filtered"] = filtered


def _quantize(state: dict, k: int | None) -> None:
    """K-means renk kuantalama; palet, kuantalanmış görüntü ve K seçimi tanısı."""
    src = state.get("filtered", state["image"])
    out = state["out"]
    q = quantize.quantize(src, k=k, seed=state["cfg"].seed, k_min=state["cfg"].k_min,
                          k_max=state["cfg"].k_max, sample=state["cfg"].kmeans_sample,
                          sil_sample=state["cfg"].silhouette_sample)
    write_image(out / "05_kuantalanmis.png", q.quantized)
    write_image(out / "05_palet.png", quantize.palette_strip(q))
    if q.scores:
        plot_k_selection(q.scores, q.k, out / "06_k_secimi.png")
    order = np.argsort(-q.counts)
    save_json(out / "kuantalama.json", {
        "k": q.k, "bilgi": q.info,
        "palet": [{"indeks": int(i), "hex": "#%02x%02x%02x" % tuple(int(c) for c in q.palette_bgr[i][::-1]),
                   "lab": [round(float(v), 1) for v in q.palette_lab[i]],
                   "oran": round(float(q.counts[i] / q.counts.sum()), 4)} for i in order]})
    state["quant"] = q


def _overlay(image: np.ndarray, quads: list[tuple[str, np.ndarray]], path: Path) -> None:
    """Bulunan dörtgenleri küçültülmüş görüntü üstüne çizer."""
    view, s = resize_max_side(image, 1600)
    view = view.copy()
    for label, q in quads:
        pts = (q * s).astype(np.int32)
        cv2.polylines(view, [pts], True, (0, 255, 0), 3, cv2.LINE_AA)
        x, y = pts.min(axis=0)
        cv2.putText(view, label, (int(x) + 10, int(y) + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2,
                    (0, 255, 255), 3, cv2.LINE_AA)
    write_image(path, view)


def _rectified(image: np.ndarray, corners: np.ndarray, out: Path, info: dict) -> dict:
    flat, H = perspective.rectify(image, corners)
    write_image(out / "02_duzeltilmis.png", flat)
    info = {**info, "koseler": np.round(corners, 1).tolist(), "homografi": H.tolist(),
            "boyut": [flat.shape[1], flat.shape[0]]}
    save_json(out / "perspektif.json", info)
    return {"image": flat, "out": out, "mod": info["mod"]}


def _perspective(image: np.ndarray, out: Path, args: argparse.Namespace, cfg: PipelineConfig
                 ) -> list[dict]:
    if args.manual_corners:
        corners = perspective.select_corners_manual(image, out / "corners_manual.json")
        if corners is not None:
            _overlay(image, [("elle", corners)], out / "01_kose.png")
            return [_rectified(image, corners, out, {"mod": "A", "yontem": "elle"})]

    if not args.single:
        regions = [r for r in scene.find_kilims(image)
                   if perspective.quad_check(r.corners, image.shape)[0]]
        if regions:
            biggest = max(r.bbox[2] * r.bbox[3] for r in regions)
            regions = [r for r in regions if r.bbox[2] * r.bbox[3] >= MULTI_MIN_RATIO * biggest]
        if len(regions) >= 2:
            _overlay(image, [(f"K{i}", r.corners) for i, r in enumerate(regions, 1)],
                     out / "00_sahne.png")
            return [_rectified(image, r.corners, out / f"k{i}",
                               {"mod": "A", "yontem": "sahne", "kilim_no": i, "kilim_sayisi": len(regions)})
                    for i, r in enumerate(regions, 1)]

    res = perspective.find_corners(image, cfg.max_side_corners)
    if res.corners is not None:
        _overlay(image, [(f"A {res.method}", res.corners)], out / "01_kose.png")
        return [_rectified(image, res.corners, out, {"mod": "A", "yontem": res.method,
                                                     "skor": round(res.score, 2), "neden": res.reason})]
    if args.interactive:
        corners = perspective.select_corners_manual(image, out / "corners_manual.json")
        if corners is not None:
            _overlay(image, [("elle", corners)], out / "01_kose.png")
            return [_rectified(image, corners, out, {"mod": "A", "yontem": "elle", "neden": res.reason})]

    angle, conf = perspective.estimate_rotation(image)
    rotated, M = perspective.rotate_image(image, angle)
    write_image(out / "02_duzeltilmis.png", rotated)
    save_json(out / "perspektif.json", {"mod": "C", "aci": round(angle, 2), "guven": round(conf, 2),
                                        "neden": res.reason, "donusum": M.tolist()})
    return [{"image": rotated, "out": out, "mod": "C"}]


if __name__ == "__main__":
    sys.exit(main())
