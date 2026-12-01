#!/usr/bin/env python3
"""Motifin Dili işlem hattı: tek bir kilim görselini uçtan uca işler.

Her aşamanın ara çıktısı `outputs/<gorsel_id>/` altına kaydedilir.
Aşamalar `src/` altındaki bağımsız modüllerdir. Bu dosya yalnızca onları sırayla çağırır.

Örnek:
    python run_pipeline.py --image kilim_dataset/oblique/x.jpg --id x
    python run_pipeline.py --image ... --id ... --manual-corners --k 6 --steps perspektif,frekans
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src import frequency, knowledge, morphology, motifs, perspective, quantize, reconstruct
from src.config import PipelineConfig
from src.io_utils import output_dir, read_image

STEPS = ["perspektif", "frekans", "kuantalama", "morfoloji", "motif", "bilgi", "yeniden"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Kilim görselini işlem hattından geçirir.")
    p.add_argument("--image", required=True, type=Path, help="İşlenecek görselin yolu")
    p.add_argument("--id", required=True, help="Görsel kimliği (çıktı klasörünün adı)")
    p.add_argument("--manual-corners", action="store_true",
                   help="Otomatik köşe bulma yerine köşeleri elle seç")
    p.add_argument("--k", default="auto",
                   help="Renk sayısı: 'auto' (elbow + silhouette) ya da tam sayı")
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
    state: dict = {"image": read_image(args.image), "out": out, "cfg": cfg}
    k = None if args.k == "auto" else int(args.k)

    # Aşama çağrıları. Her biri `state`'i okur/günceller ve ara çıktısını `out` altına yazar.
    # Perspektif dışındakiler geçici yer tutuculardır; her aşama uygulandıkça gerçek
    # girdileri (etiket haritası, palet, bileşenler) ve parametreleriyle değiştirilecek.
    actions = {
        "perspektif": lambda: _perspective(state, args.manual_corners),
        "frekans": lambda: frequency.gaussian_lowpass(state["image"], cutoff=0.0),
        "kuantalama": lambda: quantize.quantize(state["image"], k=k, seed=cfg.seed),
        "morfoloji": lambda: morphology.extract_components(state["image"], min_area=0),
        "motif": lambda: motifs.group_components([]),
        "bilgi": lambda: knowledge.load_knowledge_base(),
        "yeniden": lambda: reconstruct.render_label_map(state["image"], state["image"]),
    }
    for step in STEPS:
        if step not in steps:
            continue
        try:
            actions[step]()
            print(f"[tamam] {step}")
        except NotImplementedError as exc:
            # Sonraki aşamalar öncekilerin çıktısına bağlı olduğu için burada durulur.
            print(f"[durdu] {step}: {exc}")
            break
    print(f"Çıktı klasörü: {out}")
    return 0


def _perspective(state: dict, manual: bool) -> None:
    image = state["image"]
    corners = None if manual else perspective.find_corners(image, state["cfg"].max_side_corners)
    if corners is None:
        corners = perspective.select_corners_manual(image, state["out"] / "corners_manual.json")
    state["image"], state["homography"] = perspective.rectify(image, corners)


if __name__ == "__main__":
    sys.exit(main())
