#!/usr/bin/env python3
"""Elle `raw/` altına konan görselleri (satıcı/müzayede fotoğrafları) kayda alır.

İki aşamalı çalışır:

1. Tarama (varsayılan): `raw/` içinde `commons_`/`met_`/`europeana_` ile başlamayan görselleri bulur.
   Çözünürlük ve pHash hesaplar, Commons görselleriyle kopya kontrolü yapar.
   `candidates/manual_candidates.csv` dosyasını oluşturur ya da günceller. Daha önce elle
   doldurulmuş alanlar korunur. Sen bu dosyada `kaynak_url`, `bolge`, `tur`, `not` ve gerekirse
   `kilim_grubu` sütunlarını doldurursun.
2. `--apply`: `kaynak_url` ve `tur` alanı dolu, otomatik elemeden geçmiş satırları `frontal/` veya
   `oblique/` klasörüne KOPYALAR ve `metadata.csv`'ye ekler.

Satıcı görsellerinde lisans `belirsiz`, güvenilirlik `dusuk` olur (spec). raw/ salt okunur.

Kullanım:
    python scripts/add_manual.py            # tara
    python scripts/add_manual.py --apply    # uygula
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import imagehash
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import (CANDIDATES_DIR, FRONTAL_DIR, KISMI_DIR, METADATA_COLUMNS,  # noqa: E402
                        METADATA_CSV, OBLIQUE_DIR, RAW_DIR, DatasetConfig)
from src.io_utils import read_csv_rows, write_csv_rows  # noqa: E402
from src.text_utils import fold  # noqa: E402

Image.MAX_IMAGE_PIXELS = 300_000_000
AUTO_PREFIXES = ("commons_", "met_", "europeana_")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
USER_FIELDS = ["kaynak_url", "bolge", "tur", "not", "kilim_grubu"]
COLUMNS = ["id", "dosya", "kaynak_url", "lisans", "erisim_tarihi", "bolge", "tur", "cozunurluk",
           "guvenilirlik", "not", "kilim_grubu", "kisa_kenar", "phash", "otomatik_karar", "neden"]
TYPE_DIRS = {"frontal": FRONTAL_DIR, "oblique": OBLIQUE_DIR, "kismi": KISMI_DIR}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", fold(text)).strip("_")[:60]


def scan(cfg: DatasetConfig) -> list[dict]:
    path = CANDIDATES_DIR / "manual_candidates.csv"
    old = {r["id"]: r for r in read_csv_rows(path)} if path.exists() else {}
    commons_hashes = {}
    elim_path = CANDIDATES_DIR / "eleme_commons.csv"
    if elim_path.exists():
        commons_hashes = {r["pageid"]: imagehash.hex_to_hash(r["phash"])
                          for r in read_csv_rows(elim_path) if r.get("phash")}

    rows, seen = [], {}
    files = sorted(f for f in RAW_DIR.iterdir()
                   if f.suffix.lower() in IMAGE_EXTS and not f.name.startswith(AUTO_PREFIXES))
    for f in files:
        image_id = f"elle_{slug(f.stem)}"
        with Image.open(f) as img:
            w, h = img.size
            if img.getexif().get(0x0112, 1) in (5, 6, 7, 8):
                w, h = h, w
            img.draft("RGB", (1024, 1024))
            phash = imagehash.phash(ImageOps.exif_transpose(img).convert("RGB"))
        row = {"id": image_id, "dosya": f.name, "lisans": "belirsiz",
               "erisim_tarihi": date.fromtimestamp(f.stat().st_mtime).isoformat(),
               "cozunurluk": f"{w}x{h}", "guvenilirlik": "dusuk", "kisa_kenar": min(w, h),
               "phash": str(phash), "tur": "oblique", "kilim_grubu": image_id,
               "kaynak_url": "", "bolge": "", "not": ""}
        for k in USER_FIELDS:  # elle doldurulanları koru
            if old.get(image_id, {}).get(k):
                row[k] = old[image_id][k]
        dup = next((f"commons_{pid}" for pid, hsh in commons_hashes.items()
                    if phash - hsh <= cfg.hash_hamming_threshold), None)
        dup = dup or next((sid for sid, hsh in seen.items()
                           if phash - hsh <= cfg.hash_hamming_threshold), None)
        if min(w, h) < cfg.min_short_edge:
            row["otomatik_karar"], row["neden"] = "ele_kucuk", f"kısa kenar {min(w, h)} px"
        elif dup:
            row["otomatik_karar"], row["neden"] = "ele_kopya", f"kopyası {dup}"
        else:
            row["otomatik_karar"], row["neden"] = "gec", ""
        seen[image_id] = phash
        rows.append(row)
    write_csv_rows(path, rows, COLUMNS)
    print(f"{len(rows)} elle eklenmiş görsel → {path.relative_to(ROOT)}")
    for r in rows:
        print(f"  [{r['otomatik_karar']}] {r['dosya']} {r['cozunurluk']} {r['neden']}"
              f"{'' if r['kaynak_url'] else '  (kaynak_url eksik)'}")
    return rows


def apply(dry_run: bool) -> None:
    rows = read_csv_rows(CANDIDATES_DIR / "manual_candidates.csv")
    meta = {r["id"]: r for r in read_csv_rows(METADATA_CSV)} if METADATA_CSV.exists() else {}
    added = 0
    for r in rows:
        if r["otomatik_karar"] != "gec" or r["tur"] not in TYPE_DIRS:
            continue
        if not r["kaynak_url"].strip():
            print(f"! {r['dosya']}: kaynak_url boş, atlandı")
            continue
        dst = TYPE_DIRS[r["tur"]] / r["dosya"]
        if not dst.exists() and not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(RAW_DIR / r["dosya"], dst)
        meta[r["id"]] = {**{k: r.get(k, "") for k in METADATA_COLUMNS},
                         "dosya": f"{r['tur']}/{r['dosya']}",
                         "bolge": r["bolge"].strip() or "belirsiz"}
        added += 1
    if not dry_run:
        write_csv_rows(METADATA_CSV, sorted(meta.values(), key=lambda m: (m["tur"], m["id"])),
                       METADATA_COLUMNS)
    print(f"{'(dry-run) ' if dry_run else ''}metadata'ya eklenen/güncellenen: {added}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Elle eklenen görselleri kayda alır.")
    p.add_argument("--apply", action="store_true", help="Doldurulmuş satırları uygula")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    if args.apply:
        apply(args.dry_run)
    else:
        scan(DatasetConfig())
    return 0


if __name__ == "__main__":
    sys.exit(main())
