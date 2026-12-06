#!/usr/bin/env python3
"""Motif şablonları: Commons "Kilim motifs" çizimlerini indirir (kararlar K-026).

Nadir motif sınıflarına eğitim örneği eklemek için kullanılır; şablonlar yalnız eğitim katına girer,
hiçbir zaman teste girmez (scripts/train_motifs.py --sablon).

- Kaynak: Wikimedia Commons, `candidates_commons.csv` içindeki `motif_ornegi` satırları (scripts/motif_guide.py
  ile aynı eşleme). Yalnız paylaşılabilir lisanslar (CC BY-SA / kamu malı).
- Boyut: genişliği 960 px'ten büyükse 960 px'lik (standart) küçük resim, değilse özgün dosya; SVG için PNG küçük resim.
- İstekler arası bekleme, tanımlı User-Agent, 429/5xx'te geri çekilme; var olan dosyanın üzerine yazılmaz.
- Çıktı: kilim_dataset/sablonlar/<sinif>__<pageid>.<uzantı> ve sablonlar.csv (atıf bilgisiyle).

Kullanım:
    python scripts/download_templates.py [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from download_candidates import download  # noqa: E402
from motif_guide import REFERENCES  # noqa: E402
from src.config import CANDIDATES_DIR, DATASET_DIR, DatasetConfig  # noqa: E402
from src.io_utils import read_csv_rows, write_csv_rows  # noqa: E402

OUT_DIR = DATASET_DIR / "sablonlar"
INDEX = OUT_DIR / "sablonlar.csv"
COLUMNS = ["sinif", "dosya", "pageid", "dosya_adi", "sayfa_url", "indirilen_url", "lisans", "lisans_url", "yazar",
           "genislik", "yukseklik", "erisim_tarihi"]
USER_AGENT = "kilim-dataset-collector/0.1 (educational research script)"
MAX_W = 960                                      # Wikimedia yalnız standart küçük resim genişliklerine izin verir
OK_LICENSE = ("CC BY-SA", "CC BY ", "CC0", "Public domain")


def target_url(row: dict) -> tuple[str, str]:
    """(indirilecek adres, uzantı). Büyük ya da SVG dosyada küçük resim, küçük raster dosyada özgün dosya."""
    w = int(row["genislik"] or 0)
    is_svg = row["mime"] == "image/svg+xml"
    if not is_svg and 0 < w <= MAX_W:
        url = row["orijinal_url"].split("?", 1)[0]  # takip parametreleri (utm_*) atılır
        return url, Path(urlparse(url).path).suffix.lower()
    thumb = row["thumb_url"].split("?", 1)[0]        # .../thumb/a/ab/Dosya.jpg/320px-Dosya.jpg
    head, tail = thumb.rsplit("/", 1)
    width = MAX_W if is_svg else min(MAX_W, w)
    tail = tail.split("px-", 1)[1]
    return f"{head}/{width}px-{tail}", Path(unquote(tail)).suffix.lower()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    cfg = DatasetConfig()
    rows = [r for r in read_csv_rows(CANDIDATES_DIR / "candidates_commons.csv") if r["on_durum"] == "motif_ornegi"]
    plan = []
    for cls, (_, needles) in REFERENCES.items():
        for r in rows:
            if any(n in r["dosya_adi"] for n in needles):
                if not r["lisans"].startswith(OK_LICENSE):
                    print(f"atlandı (lisans {r['lisans']}): {r['dosya_adi']}")
                    continue
                url, ext = target_url(r)
                plan.append((cls, r, url, OUT_DIR / f"{cls}__{r['pageid']}{ext}"))
    print(f"{len(plan)} dosya · kaynak Wikimedia Commons · lisanslar: "
          f"{sorted({r['lisans'] for _, r, _, _ in plan})}")
    if args.dry_run:
        for cls, r, url, dest in plan:
            print(f"  {cls:16s} {dest.name:32s} {url}")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    index = {r["dosya"]: r for r in read_csv_rows(INDEX)} if INDEX.exists() else {}
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    for i, (cls, r, url, dest) in enumerate(plan, 1):
        rel = dest.relative_to(DATASET_DIR).as_posix()
        if dest.exists():
            print(f"[{i}/{len(plan)}] var, atlandı: {dest.name}")
        else:
            download(session, url, dest, 0, cfg)
            print(f"[{i}/{len(plan)}] indirildi: {dest.name}", flush=True)
            time.sleep(cfg.request_delay_s if hasattr(cfg, "request_delay_s") else 2.0)
        from PIL import Image
        with Image.open(dest) as im:
            w, h = im.size
        index[rel] = {"sinif": cls, "dosya": rel, "pageid": r["pageid"], "dosya_adi": r["dosya_adi"],
                      "sayfa_url": r["sayfa_url"], "indirilen_url": url, "lisans": r["lisans"],
                      "lisans_url": r["lisans_url"], "yazar": r["yazar"], "genislik": w, "yukseklik": h,
                      "erisim_tarihi": date.today().isoformat()}
    write_csv_rows(INDEX, sorted(index.values(), key=lambda x: x["dosya"]), COLUMNS)
    print(f"Yazıldı: {INDEX.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
