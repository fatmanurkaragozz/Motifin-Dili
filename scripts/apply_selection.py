#!/usr/bin/env python3
"""Elle seçimi uygular: `raw/` → `frontal/` veya `oblique/` KOPYALAR ve `metadata.csv`'yi doldurur.

Seçim dosyası `secim_commons.html` sayfasındaki "CSV indir" düğmesiyle alınır
(sütunlar: pageid, karar, bolge, kilim_no, not). `karar=coklu` olan fotoğrafların
`crop_multi.py` ile kırpılmış kilimleri ayrı görseller olarak eklenir.

Güvenlik kuralları:
- `raw/` salt okunur; dosyalar kopyalanır, taşınmaz.
- Hedefte aynı adlı dosya varsa üzerine yazılmaz.
- Görsel daha önce diğer türe kopyalanmışsa silinmez, uyarı verilir (silme onay gerektirir).
- `metadata.csv`'de başka kaynaklardan gelen satırlar (ör. elle eklenen satıcı görselleri) korunur.

Kullanım:
    python scripts/apply_selection.py --selection ~/Downloads/secim_commons.csv --dry-run
    python scripts/apply_selection.py --selection ~/Downloads/secim_commons.csv
"""
from __future__ import annotations

import argparse
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import (CANDIDATES_DIR, CROPS_DIR, FRONTAL_DIR, KISMI_DIR,  # noqa: E402
                        METADATA_COLUMNS, METADATA_CSV, OBLIQUE_DIR, RAW_DIR)
from src.io_utils import read_commons_candidates, read_csv_rows, write_csv_rows  # noqa: E402

TYPE_DIRS = {"frontal": FRONTAL_DIR, "oblique": OBLIQUE_DIR, "kismi": KISMI_DIR}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Elle seçimi uygular ve metadata.csv'yi doldurur.")
    p.add_argument("--selection", type=Path, default=CANDIDATES_DIR / "secim_commons.csv")
    p.add_argument("--dry-run", action="store_true", help="Kopyalamaz, yazmaz; yalnızca raporlar")
    args = p.parse_args(argv)

    selection = read_csv_rows(args.selection.expanduser())
    elim = {r["pageid"]: r for r in read_csv_rows(CANDIDATES_DIR / "eleme_commons.csv")}
    cand = read_commons_candidates()  # temel + ortam aday listeleri
    log = {r["pageid"]: r for r in read_csv_rows(CANDIDATES_DIR / "downloads_commons.csv")}
    meta = {r["id"]: r for r in read_csv_rows(METADATA_CSV)} if METADATA_CSV.exists() else {}

    crops_path = CANDIDATES_DIR / "crops_commons.csv"
    crops = read_csv_rows(crops_path) if crops_path.exists() else []

    # Uygulanacak öğeler: (seçim satırı, id, kaynak dosya, tür, genişlik, yükseklik, ek not)
    items, warnings_pre = [], []
    for s in selection:
        pid, karar = s["pageid"], s["karar"].strip()
        e = elim[pid]
        if karar in TYPE_DIRS:
            items.append((s, f"commons_{pid}", RAW_DIR / e["dosya"], karar,
                          e["genislik"], e["yukseklik"], ""))
        elif karar == "coklu":
            mine = [c for c in crops if c["pageid"] == pid]
            if not mine:
                print(f"! commons_{pid} 'çoklu' ama henüz kırpılmadı (scripts/crop_multi.py)")
            for c in mine:
                if c["otomatik_karar"] == "gec" and c["tur"] in TYPE_DIRS:
                    items.append((s, c["crop_id"], CROPS_DIR / c["dosya"], c["tur"], c["w"], c["h"],
                                  f"kırpıldı: commons_{pid} x={c['x']} y={c['y']} "
                                  f"w={c['w']} h={c['h']}"))
        if karar not in TYPE_DIRS and f"commons_{pid}" in meta:
            warnings_pre.append(f"commons_{pid} metadata'da var ama artık '{karar or 'işaretsiz'}'. "
                                f"Dosya ve satır silinmedi, onayınla kaldırılabilir.")

    copied, skipped, warnings = 0, 0, warnings_pre
    for s, image_id, src, karar, width, height, crop_note in items:
        pid = s["pageid"]
        e, c = elim[pid], cand[pid]
        name = src.name
        dst = TYPE_DIRS[karar] / name
        other = [d / name for t, d in TYPE_DIRS.items() if t != karar and (d / name).exists()]
        if other:
            warnings.append(f"{image_id} hem '{karar}' seçildi hem {other[0].parent.name}/ içinde var; "
                            f"kopyalanmadı. Hangisi doğruysa söyle, diğerini onayınla silerim.")
            continue
        if dst.exists():
            skipped += 1
        else:
            copied += 1
            if not args.dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        notes = [s.get("not", "").strip(), crop_note, f"varyant={e['varyant']}", e.get("notlar", "")]
        meta[image_id] = {
            "id": image_id,
            "dosya": f"{karar}/{name}",
            "kaynak_url": c["sayfa_url"],
            "lisans": c["lisans"] or "belirsiz",
            "erisim_tarihi": log[pid]["indirme_tarihi"],
            "bolge": s.get("bolge", "").strip() or "belirsiz",
            "tur": karar,
            "cozunurluk": f"{width}x{height}",
            "guvenilirlik": e["guvenilirlik_onerisi"],
            "not": "; ".join(n for n in notes if n),
            "kilim_grubu": s.get("kilim_no", "").strip() or image_id,
        }

    rows = sorted(meta.values(), key=lambda r: (r["tur"], r["id"]))
    if not args.dry_run:
        write_csv_rows(METADATA_CSV, rows, METADATA_COLUMNS)

    commons = [r for r in rows if r["id"].startswith("commons_")]
    print(f"{'(dry-run) ' if args.dry_run else ''}kopyalanan: {copied}, zaten vardı: {skipped}")
    print("Tür: " + ", ".join(f"{k}={v}" for k, v in Counter(r["tur"] for r in commons).items()))
    print("Bölge: " + ", ".join(f"{k}={v}" for k, v in Counter(r["bolge"] for r in commons).most_common()))
    print(f"Farklı kilim (kilim_grubu): {len({r['kilim_grubu'] for r in commons})}")
    print("Güvenilirlik: " + ", ".join(
        f"{k}={v}" for k, v in Counter(r["guvenilirlik"] for r in commons).items()))
    for w in warnings:
        print("! " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
