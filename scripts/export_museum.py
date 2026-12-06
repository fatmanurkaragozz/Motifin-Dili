#!/usr/bin/env python3
"""Sanal müze verisi: web/data/kilims.json + dokular ve SVG çizimler (kararlar K-025).

Müzede yalnız elle kontrol edilmiş motif etiketi olan Commons kilimleri bulunur (durum=tamam). Satıcı
görselleri müzeye girmez. Her kilim için:
- Düzeltilmiş görsel (synthetic/kaynak/<id>.jpg): web/data/img/<id>.webp (uzun kenar 2048) ve
  <id>_m.webp (mobil, 1024).
- Dijital yeniden çizim: işlem hattı (frekans → kuantalama → morfoloji → yeniden) düzeltilmiş görsel
  üzerinde çalıştırılır → web/data/svg/<id>.svg ve palet.
- Motif kutuları annotations/motifler.csv'den, görsel boyutundan bağımsız olsun diye 0-1 aralığında.
- Anlatı: elle kontrol edilmiş etiketlerin sayılarından `src/narrative.py` ile (yalnız kaynaklı yorumlar).
- Atıf (CC BY-SA): başlık, yazar, lisans ve kaynak bağlantısı.

Görseller ve SVG'ler git'e girmez (K-001); kilims.json izlenir.

Kullanım:
    python scripts/export_museum.py
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run_pipeline  # noqa: E402
from src.config import DATASET_DIR, METADATA_CSV, SYNTHETIC_DIR  # noqa: E402
from src.io_utils import read_commons_candidates, read_csv_rows, read_image  # noqa: E402
from src.knowledge import load_knowledge_base  # noqa: E402
from src.narrative import build_narrative  # noqa: E402

WEB_DATA = ROOT / "web" / "data"
SIZES = {"": 2048, "_m": 1024}
LABEL_SOURCE = "elle kontrol edilmiş"


def clean_title(file_name: str) -> str:
    """Commons dosya adını okunur başlığa çevirir (uzantı, sondaki fotoğraf numarası atılır)."""
    t = re.sub(r"\.(jpe?g|png|tiff?)$", "", file_name, flags=re.I).replace("_", " ")
    t = re.sub(r"\s+\d{1,5}$", "", t).strip()
    return t[:1].upper() + t[1:]


def clean_author(name: str) -> str:
    """Commons yazar alanındaki tekrarı giderir ("Unknown artist Unknown artist" → "Unknown artist")."""
    words = name.split()
    half = len(words) // 2
    if len(words) % 2 == 0 and half and words[:half] == words[half:]:
        return " ".join(words[:half])
    return name.strip()


def kilim_ids() -> list[str]:
    status = {r["id"]: r["durum"] for r in read_csv_rows(DATASET_DIR / "annotations" / "motifler_durum.csv")}
    return sorted(i for i, d in status.items() if d == "tamam" and i.startswith("commons_"))


def export_one(kid: str, meta: dict, cand: dict, boxes: list[dict], kb: dict, tmp: Path) -> dict:
    img = read_image(SYNTHETIC_DIR / "kaynak" / f"{kid}.jpg")
    H, W = img.shape[:2]
    for suffix, side in SIZES.items():
        s = min(1.0, side / max(H, W))
        small = cv2.resize(img, (round(W * s), round(H * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
        ok, buf = cv2.imencode(".webp", small, [cv2.IMWRITE_WEBP_QUALITY, 86])
        assert ok, kid
        (WEB_DATA / "img" / f"{kid}{suffix}.webp").write_bytes(buf.tobytes())
    out = tmp / kid
    run_pipeline.run(img, out, steps=["frekans", "kuantalama", "morfoloji", "yeniden"], verbose=False)
    shutil.copy(out / "09_yeniden.svg", WEB_DATA / "svg" / f"{kid}.svg")
    palette = json.loads((out / "kuantalama.json").read_text(encoding="utf-8"))["palet"]
    counts = Counter(b["sinif"] for b in boxes)
    pid = re.match(r"commons_(\d+)", kid).group(1)
    c = cand[pid]
    return {
        "id": kid,
        "baslik": clean_title(c["dosya_adi"]),
        "atif": {"yazar": clean_author(c["yazar"]), "lisans": meta["lisans"], "lisans_url": c["lisans_url"],
                 "kaynak_url": meta["kaynak_url"], "dosya_adi": c["dosya_adi"]},
        "bolge": meta["bolge"], "tur": meta["tur"],
        "boyut": [W, H],
        "gorsel": f"data/img/{kid}.webp", "gorsel_mobil": f"data/img/{kid}_m.webp",
        "svg": f"data/svg/{kid}.svg",
        "palet": [{"hex": p["hex"], "oran": p["oran"]} for p in palette],
        "etiket_kaynagi": LABEL_SOURCE,
        "motifler": [{"sinif": b["sinif"], "ad": kb["motifler"].get(b["sinif"], {}).get("adlar", {}).get("tr", b["sinif"]),
                      "kutu": [round(int(b["x"]) / W, 4), round(int(b["y"]) / H, 4),
                               round(int(b["w"]) / W, 4), round(int(b["h"]) / H, 4)]} for b in boxes],
        "anlati": build_narrative(dict(counts), kb),
    }


def main(argv: list[str] | None = None) -> int:
    ids = kilim_ids()
    meta = {r["id"]: r for r in read_csv_rows(METADATA_CSV)}
    cand = read_commons_candidates()
    kb = load_knowledge_base()
    by_id: dict[str, list[dict]] = {}
    for b in read_csv_rows(DATASET_DIR / "annotations" / "motifler.csv"):
        by_id.setdefault(b["id"], []).append(b)
    for sub in ("img", "svg"):
        (WEB_DATA / sub).mkdir(parents=True, exist_ok=True)
    kilims = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, kid in enumerate(ids, 1):
            if kid not in meta or not meta[kid]["lisans"] or meta[kid]["lisans"] == "belirsiz":
                print(f"atlandı (lisans): {kid}")
                continue
            kilims.append(export_one(kid, meta[kid], cand, by_id.get(kid, []), kb, Path(tmp)))
            print(f"[{i}/{len(ids)}] {kid}: {len(by_id.get(kid, []))} motif", flush=True)
    doc = {"surum": 1, "bilgi_tabani_surumu": kb["surum"], "temalar": kb["temalar"],
           "uyari": "Motifler elle kontrol edilmiş etiketlerdir; yorumlar kaynaklarda geçen yorumlardır, kesin anlam değildir.",
           "kilimler": kilims}
    (WEB_DATA / "kilims.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Yazıldı: web/data/kilims.json ({len(kilims)} kilim)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
