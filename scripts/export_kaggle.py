#!/usr/bin/env python3
"""Kaggle dışa aktarım paketi: yalnız Commons görselleri + sentetik set + ek açıklamalar (plan Adım 11).

Yükleme YAPMAZ; yalnızca yerel bir klasör hazırlar. Yüklemeyi kullanıcı Kaggle CLI ile kendisi yapar:
    kaggle datasets create -p outputs/kaggle/motifin-dili-kilim --dir-mode zip

Kurallar:
- Satıcı görselleri (`elle_*`, lisans belirsiz) pakete GİRMEZ; ek açıklamalardaki satırları da çıkarılır.
- Her yayımlanan görsel için CREDITS.csv'de yazar, lisans ve kaynak bağlantısı bulunur (CC BY-SA atıf şartı).
  Sentetik görsellerde kaynak görselin yazarı/lisansı ve yapılan değişiklik yazılır.
- Hedef klasör varsa ve boş değilse durur (üzerine yazmaz, silmez).

Paket yapısı:
    README.md, LICENSE.txt, CREDITS.csv, metadata.csv, dataset-metadata.json
    real/{frontal,oblique,kismi}/            gerçek fotoğraflar (Commons)
    synthetic/{kaynak,tam,kismi_kenar,orta,zor_arka_plan,coklu}/ + synthetic_index.csv, coklu_index.csv
    annotations/corners_frontal.csv, corners_oblique.csv, motifler.csv

Kullanım:
    python scripts/export_kaggle.py [--out outputs/kaggle/motifin-dili-kilim] [--dry-run] [--kullanici AD]
    python scripts/export_kaggle.py --out <var olan paket> --kullanici AD --yalniz-kart
        # yalnız README.md + dataset-metadata.json yenilenir (görseller kopyalanmaz); sonra:
        # kaggle datasets metadata --update -p <paket>   (Kaggle'daki açıklama, etiketler, sütun açıklamaları)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import DATASET_DIR, DOCS_DIR, METADATA_CSV, OUTPUTS_DIR, SYNTHETIC_DIR  # noqa: E402
from src.io_utils import read_commons_candidates, read_csv_rows, write_csv_rows  # noqa: E402

DEFAULT_OUT = OUTPUTS_DIR / "kaggle" / "motifin-dili-kilim"
CARD_TEMPLATE = DOCS_DIR / "kaggle_veri_karti.md"
ANN_DIR = DATASET_DIR / "annotations"
PACKAGE_LICENSE = "CC BY-SA 4.0"
PACKAGE_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"

META_COLUMNS = ["id", "dosya", "baslik", "yazar", "lisans", "lisans_url", "kaynak_url", "erisim_tarihi",
                "bolge", "tur", "cozunurluk", "kilim_grubu", "not"]
CREDIT_COLUMNS = ["dosya", "kaynak_id", "baslik", "yazar", "lisans", "lisans_url", "kaynak_url",
                  "kaynak_lisans", "degisiklik"]

CHANGE_REAL = "değiştirilmedi (Wikimedia Commons'taki küçük boyutlu sürüm)"
CHANGE_ORIGINAL = "değiştirilmedi (Wikimedia Commons orijinal dosyası)"
CHANGE_CROP = "çok kilimli fotoğraftan tek kilim kırpıldı"
CHANGE_SOURCE = "kilimin dört köşesine göre perspektifi düzeltildi ve kilim sınırına kırpıldı"
CHANGE_SYN = ("sentetik: perspektif dönüşümü (homografi), prosedürel arka plan, saçak ve "
              "fotometrik bozulma eklendi")
CHANGE_MULTI = "sentetik çoklu sahne: birden çok kilim perspektifle yerleştirildi, arka plan eklendi"


def _pageid(kid: str) -> str:
    m = re.match(r"commons_(\d+)", kid)
    if not m:
        raise ValueError(f"Commons kimliği değil: {kid}")
    return m.group(1)


def _change_for(meta_row: dict) -> str:
    note = meta_row.get("not", "")
    if note.startswith("kırpıldı"):
        return CHANGE_CROP
    return CHANGE_ORIGINAL if "varyant=orijinal" in note else CHANGE_REAL


def build_plan() -> dict:
    """Kopyalanacak dosyaları ve yazılacak tabloları hazırlar; diske yazmaz."""
    cand = read_commons_candidates()   # pageid → yazar, lisans bağlantısı, dosya adı
    meta = [r for r in read_csv_rows(METADATA_CSV) if r["id"].startswith("commons_")]
    by_id = {r["id"]: r for r in meta}
    copies: list[tuple[Path, str]] = []       # (kaynak yol, paket içi yol)
    meta_out, credits = [], []

    def credit_of(kid: str) -> dict:
        c = cand[_pageid(kid)]
        return {"baslik": c["dosya_adi"], "yazar": c["yazar"], "lisans": by_id[kid]["lisans"],
                "lisans_url": c["lisans_url"], "kaynak_url": by_id[kid]["kaynak_url"]}

    # 1) Gerçek fotoğraflar
    for r in meta:
        dst = f"real/{r['dosya']}"                       # frontal/x.jpg → real/frontal/x.jpg
        copies.append((DATASET_DIR / r["dosya"], dst))
        cr = credit_of(r["id"])
        meta_out.append({**{k: r.get(k, "") for k in META_COLUMNS}, **cr, "dosya": dst})
        credits.append({"dosya": dst, "kaynak_id": r["id"], **cr, "kaynak_lisans": cr["lisans"],
                        "degisiklik": _change_for(r)})

    # 2) Sentetik kaynaklar (düzleştirilmiş kilimler) ve sentetik görseller
    syn = read_csv_rows(SYNTHETIC_DIR / "synthetic_index.csv")
    multi = read_csv_rows(SYNTHETIC_DIR / "coklu_index.csv")
    used = sorted({r["kaynak_id"] for r in syn} | {r["kaynak_id"] for r in multi})
    foreign = [k for k in used if k not in by_id]
    if foreign:                                          # lisans güvencesi: yalnız Commons kaynak
        raise SystemExit(f"Sentetik kaynaklarda Commons dışı görsel var: {foreign}")

    def derived_credit(dst: str, kids: list[str], change: str) -> dict:
        crs = [credit_of(k) for k in kids]
        join = lambda key: " | ".join(dict.fromkeys(c[key] for c in crs))  # noqa: E731 (sıra korunur, tekrarsız)
        return {"dosya": dst, "kaynak_id": " | ".join(kids), "baslik": join("baslik"), "yazar": join("yazar"),
                "lisans": PACKAGE_LICENSE, "lisans_url": PACKAGE_LICENSE_URL, "kaynak_url": join("kaynak_url"),
                "kaynak_lisans": join("lisans"), "degisiklik": change}

    for kid in used:
        dst = f"synthetic/kaynak/{kid}.jpg"
        copies.append((SYNTHETIC_DIR / "kaynak" / f"{kid}.jpg", dst))
        credits.append(derived_credit(dst, [kid], CHANGE_SOURCE))
    syn_out = []
    for r in syn:
        dst = f"synthetic/{r['dosya']}"
        copies.append((SYNTHETIC_DIR / r["dosya"], dst))
        credits.append(derived_credit(dst, [r["kaynak_id"]], CHANGE_SYN))
        syn_out.append({**r, "dosya": dst, "kaynak_dosya": f"synthetic/kaynak/{r['kaynak_id']}.jpg"})
    multi_out, scenes = [], {}
    for r in multi:
        dst = f"synthetic/{r['dosya']}"
        scenes.setdefault(dst, []).append(r["kaynak_id"])
        multi_out.append({**r, "dosya": dst, "kaynak_dosya": f"synthetic/kaynak/{r['kaynak_id']}.jpg"})
    for dst, kids in scenes.items():
        copies.append((SYNTHETIC_DIR / dst.removeprefix("synthetic/"), dst))
        credits.append(derived_credit(dst, kids, CHANGE_MULTI))

    # 3) Ek açıklamalar: yollar paket köküne göre; satıcı satırları çıkarılır
    ann = {}
    for name in ("corners_frontal", "corners_oblique"):
        rows = [r for r in read_csv_rows(ANN_DIR / f"{name}.csv") if r["id"] in by_id]
        ann[name] = [{**r, "dosya": f"real/{r['dosya']}"} for r in rows]
    status = {r["id"]: r["durum"] for r in read_csv_rows(ANN_DIR / "motifler_durum.csv")}
    ann["motifler"] = [{"dosya": f"synthetic/kaynak/{r['id']}.jpg", **r}
                       for r in read_csv_rows(ANN_DIR / "motifler.csv")
                       if status.get(r["id"]) == "tamam" and r["id"] in by_id]
    missing_src = sorted({r["id"] for r in ann["motifler"]} - set(used))
    if missing_src:
        raise SystemExit(f"Motif etiketli görsel sentetik kaynakta yok: {missing_src}")

    missing = [str(src) for src, _ in copies if not src.exists()]
    if missing:
        raise SystemExit(f"{len(missing)} dosya bulunamadı, ilk: {missing[:3]}")
    return {"copies": copies, "meta": meta_out, "credits": credits, "syn": syn_out, "multi": multi_out,
            "ann": ann, "syn_cols": list(syn[0].keys()) + ["kaynak_dosya"],
            "multi_cols": list(multi[0].keys()) + ["kaynak_dosya"]}


# Motif sınıfları: Türkçe adı ve İngilizce karşılığı (kartın İngilizce bölümü için)
MOTIF_NAMES = {
    "elibelinde": ("eli belinde", "hands on hips"), "kocboynuzu": ("koçboynuzu", "ram's horn"),
    "kurt_agzi": ("kurt ağzı", "wolf's mouth"), "el_parmak_tarak": ("el, parmak, tarak", "hand, finger, comb"),
    "goz": ("göz", "eye"), "hac": ("haç", "cross"), "yildiz": ("yıldız", "star"), "cengel": ("çengel", "hook"),
    "muska": ("muska", "amulet"), "su_yolu": ("su yolu", "running water"), "akrep": ("akrep", "scorpion"),
    "hayat_agaci": ("hayat ağacı", "tree of life"), "kupe": ("küpe", "earring"), "diger": ("diğer", "other"),
}

TITLE = "Motifin Dili: Anatolian Kilim Images"
SUBTITLE = "Kilim (flat-woven rug) photos, synthetic perspective set, corner & motif labels"
KEYWORDS = ["computer vision", "object detection", "image", "art", "history"]   # Kaggle sınırı: en çok 5


def _fields(*specs: tuple[str, str, str]) -> dict:
    return {"fields": [{"name": n, "type": t, "description": d} for n, t, d in specs]}


_CORNERS = ("x1", "numeric", "Top-left corner x (px)"), ("y1", "numeric", "Top-left corner y (px)"), \
    ("x2", "numeric", "Top-right corner x (px)"), ("y2", "numeric", "Top-right corner y (px)"), \
    ("x3", "numeric", "Bottom-right corner x (px)"), ("y3", "numeric", "Bottom-right corner y (px)"), \
    ("x4", "numeric", "Bottom-left corner x (px)"), ("y4", "numeric", "Bottom-left corner y (px)")
_CORNER_FILE = _fields(
    ("id", "id", "Image id (commons_{pageid})"), ("dosya", "string", "Image path"),
    ("genislik", "integer", "Image width (px)"), ("yukseklik", "integer", "Image height (px)"), *_CORNERS,
    ("durum", "string", "Status: tamam = done, tum_kare = kilim fills the whole frame"),
    ("oneri_hatasi_px", "numeric", "Largest distance between automatic suggestion and final mark; 0 = accepted as is"),
    ("tarih", "datetime", "Annotation date"))

RESOURCES = [
    {"path": "README.md", "description": "Dataset card in English and Turkish."},
    {"path": "LICENSE.txt", "description": "Licence summary. Each file keeps its own licence; see CREDITS.csv."},
    {"path": "CREDITS.csv", "description": "Author, licence, source page and modification for every image file.",
     "schema": _fields(
         ("dosya", "string", "File path in this dataset"), ("kaynak_id", "id", "Source Commons image id"),
         ("baslik", "string", "Wikimedia Commons file title"), ("yazar", "string", "Author / photographer"),
         ("lisans", "string", "Licence of this file"), ("lisans_url", "url", "Licence URL"),
         ("kaynak_url", "url", "Wikimedia Commons source page"),
         ("kaynak_lisans", "string", "Licence of the source photo"),
         ("degisiklik", "string", "Modification made (in Turkish; e.g. 'değiştirilmedi' = unchanged)"))},
    {"path": "metadata.csv", "description": "One row per real photograph (real/): source, licence, viewpoint type and kilim group.",
     "schema": _fields(
         ("id", "id", "commons_{pageid}; _k{n} suffix = kilim cropped from a multi-kilim photo"),
         ("dosya", "string", "Image path"), ("baslik", "string", "Wikimedia Commons file title"),
         ("yazar", "string", "Author / photographer"), ("lisans", "string", "Licence"),
         ("lisans_url", "url", "Licence URL"), ("kaynak_url", "url", "Wikimedia Commons source page"),
         ("erisim_tarihi", "datetime", "Date retrieved from Commons"),
         ("bolge", "string", "Origin from the description: town/province, Anadolu-genel (general Anatolian) or belirsiz (unknown)"),
         ("tur", "string", "Viewpoint: frontal, oblique or kismi (partial)"),
         ("cozunurluk", "string", "Width x height in pixels"),
         ("kilim_grubu", "string", "Same code for photos of the same kilim; split train/test by this column"),
         ("not", "string", "Commons version (thumb width or original), crop box, origin notes"))},
    {"path": "annotations/corners_frontal.csv", "description": "Hand-checked four-corner annotations for frontal photos.",
     "schema": _CORNER_FILE},
    {"path": "annotations/corners_oblique.csv", "description": "Hand-checked four-corner annotations for oblique photos.",
     "schema": _CORNER_FILE},
    {"path": "annotations/motifler.csv",
     "description": "Motif bounding boxes on rectified kilims (synthetic/kaynak/), 13 traditional motif classes.",
     "schema": _fields(
         ("dosya", "string", "Rectified image path (synthetic/kaynak/)"), ("id", "id", "Kilim image id"),
         ("kutu_no", "integer", "Box number within the image"),
         ("sinif", "string", "Motif class (Turkish ASCII name; English names in the dataset card)"),
         ("x", "integer", "Box left (px)"), ("y", "integer", "Box top (px)"),
         ("w", "integer", "Box width (px)"), ("h", "integer", "Box height (px)"),
         ("genislik", "integer", "Image width (px)"), ("yukseklik", "integer", "Image height (px)"),
         ("kaynak", "string", "Box origin: kullanici = drawn by owner, claude_oneri = AI-suggested and checked, kullanici_duzeltme = suggested box with class corrected"),
         ("tarih", "datetime", "Annotation date"))},
    {"path": "synthetic/synthetic_index.csv",
     "description": "One row per synthetic perspective image: source kilim, scenario, exact homography and corners.",
     "schema": _fields(
         ("id", "id", "Synthetic image id"), ("dosya", "string", "Image path"),
         ("kaynak_id", "id", "Source kilim id"), ("kilim_grubu", "string", "Kilim group of the source; use for grouped splits"),
         ("kaynak_lisans", "string", "Licence of the source photo"),
         ("senaryo", "string", "Scenario: tam (full), kismi_kenar (one edge), orta (middle only), zor_arka_plan (hard background)"),
         ("zorluk", "string", "Difficulty: kolay (easy), orta (medium), zor (hard)"),
         ("seed", "integer", "Per-image seed; regenerates the image byte for byte"),
         ("arka_plan", "string", "Background: duz plain, duvar wall, beton concrete, ahsap wood, ahsap_koyu dark wood, benzer_renk kilim-like colour, desenli patterned"),
         ("sacak", "integer", "Fringe added (1/0)"),
         ("genislik", "integer", "Image width (px)"), ("yukseklik", "integer", "Image height (px)"),
         ("kaynak_genislik", "integer", "Source image width (px)"), ("kaynak_yukseklik", "integer", "Source image height (px)"),
         *[(f"h{i}{j}", "numeric", f"Homography source->synthetic, row {i} column {j}") for i in (1, 2, 3) for j in (1, 2, 3)],
         *_CORNERS,
         ("kose_gorunur", "string", "Visibility of the four corners in order TL,TR,BR,BL (1111 = all visible)"),
         ("gorunen_kenarlar", "string", "Visible edges: ust top, sag right, alt bottom, sol left"),
         ("fotometrik", "string", "Photometric changes: k contrast, p brightness, g colour gains, golge shadow, gurultu noise, bulaniklik blur, jpeg quality"),
         ("kaynak_dosya", "string", "Rectified source image path"))},
    {"path": "synthetic/coklu_index.csv",
     "description": "One row per kilim in a synthetic multi-kilim scene (synthetic/coklu/): corners and bounding box.",
     "schema": _fields(
         ("sahne_id", "id", "Scene id"), ("dosya", "string", "Scene image path"),
         ("kilim_sayisi", "integer", "Number of kilims in the scene"), ("kilim_no", "integer", "Kilim number in the scene"),
         ("kaynak_id", "id", "Source kilim id"), ("kilim_grubu", "string", "Kilim group of the source"),
         ("seed", "integer", "Scene seed"), ("genislik", "integer", "Scene width (px)"), ("yukseklik", "integer", "Scene height (px)"),
         *_CORNERS,
         ("bbox_x", "integer", "Bounding box left (px)"), ("bbox_y", "integer", "Bounding box top (px)"),
         ("bbox_w", "integer", "Bounding box width (px)"), ("bbox_h", "integer", "Bounding box height (px)"),
         ("sacak", "integer", "Fringe added (1/0)"), ("etiket_plakasi", "integer", "Museum-style label plate added (1/0)"),
         ("kaynak_dosya", "string", "Rectified source image path"))},
]


SOURCES = ("Wikimedia Commons (https://commons.wikimedia.org): categories on Turkish/Anatolian kilims "
           "(e.g. \"Turkish kilims\") and keyword searches. 128 photographs; author and licence of every file are "
           "listed in CREDITS.csv. Synthetic images were generated from these photos with the project code: "
           "https://github.com/fatmanurkaragozz/Motifin-Dili")


def kaggle_metadata(card: str, kullanici: str) -> dict:
    # isPrivate False: veri seti 2026-12-06'da kullanıcı kararıyla herkese açıldı; --update bunu geri gizlemesin.
    # Not: "kaggle datasets metadata --update" dosya/sütun açıklamalarını (resources) yol adıyla eşler; zip içindeki
    # CSV'ler için de çalışır. Yeni sürüm yüklemek bu açıklamaları sıfırlar: sürümden sonra --update yeniden çalıştırılır.
    return {"title": TITLE, "subtitle": SUBTITLE, "id": f"{kullanici}/motifin-dili-anatolian-kilims",
            "isPrivate": False, "licenses": [{"name": "CC-BY-SA-4.0"}], "keywords": KEYWORDS,
            "userSpecifiedSources": SOURCES, "resources": RESOURCES, "description": card}


def counts(plan: dict) -> dict:
    real = Counter(r["tur"] for r in plan["meta"])
    syn = Counter(r["senaryo"] for r in plan["syn"])
    lic = Counter(r["lisans"] for r in plan["meta"])
    motif = Counter(r["sinif"] for r in plan["ann"]["motifler"])
    return {
        "n_real": len(plan["meta"]), "n_frontal": real["frontal"], "n_oblique": real["oblique"],
        "n_kismi": real["kismi"], "n_kaynak": sum(1 for _, d in plan["copies"] if d.startswith("synthetic/kaynak/")),
        "n_syn": len(plan["syn"]), "n_tam": syn["tam"], "n_kismi_kenar": syn["kismi_kenar"],
        "n_orta": syn["orta"], "n_zor": syn["zor_arka_plan"],
        "n_scene": len({r["dosya"] for r in plan["multi"]}), "n_scene_kilim": len(plan["multi"]),
        "n_files": len(plan["copies"]),
        "n_lic_bysa4": lic["CC BY-SA 4.0"], "n_lic_bysa3": lic["CC BY-SA 3.0"], "n_lic_pd": lic["Public domain"],
        "n_corner_f": len(plan["ann"]["corners_frontal"]), "n_corner_o": len(plan["ann"]["corners_oblique"]),
        "n_motif_box": sum(motif.values()), "n_motif_img": len({r["id"] for r in plan["ann"]["motifler"]}),
        "motif_table": "\n".join(f"| `{c}` | {n} |" for c, n in motif.most_common()),
        "motif_table_en": "\n".join(f"| `{c}` | {MOTIF_NAMES[c][0]} | {MOTIF_NAMES[c][1]} | {n} |"
                                     for c, n in motif.most_common()),
        "n_groups": len({r["kilim_grubu"] for r in plan["meta"]}),
    }


LICENSE_TEXT = """Bu paketteki her dosyanın lisansı CREDITS.csv dosyasında ayrı ayrı yazılıdır.

- Gerçek fotoğraflar (real/): Wikimedia Commons'taki özgün lisanslarıyla dağıtılır
  (CC BY-SA 4.0, CC BY-SA 3.0 veya kamu malı). Yazar ve kaynak bağlantısı CREDITS.csv'dedir.
- Sentetik görseller (synthetic/) ve ek açıklamalar (annotations/, *_index.csv):
  CC BY-SA 4.0. Kaynak görsellerin yazarları CREDITS.csv'de belirtilmiştir.

CC BY-SA 4.0 yasal metni: https://creativecommons.org/licenses/by-sa/4.0/legalcode
CC BY-SA 3.0 yasal metni: https://creativecommons.org/licenses/by-sa/3.0/legalcode

This package is distributed per file; see CREDITS.csv for the author, license and source of every image.
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--dry-run", action="store_true", help="Yalnız sayıları göster, dosya yazma")
    p.add_argument("--kullanici", default="KULLANICI_ADI", help="Kaggle kullanıcı adı (veri seti kimliği için)")
    p.add_argument("--yalniz-kart", action="store_true",
                   help="Var olan pakette yalnız README.md ve dataset-metadata.json'u yenile")
    args = p.parse_args(argv)
    plan = build_plan()
    c = counts(plan)
    size = sum(src.stat().st_size for src, _ in plan["copies"]) / 1e6
    print(f"Paket: {c['n_files']} görsel, ~{size:.0f} MB | gerçek {c['n_real']} "
          f"(frontal {c['n_frontal']}, oblique {c['n_oblique']}, kismi {c['n_kismi']}) | "
          f"sentetik {c['n_syn']} + {c['n_scene']} çoklu sahne + {c['n_kaynak']} kaynak | "
          f"köşe {c['n_corner_f']}+{c['n_corner_o']} | motif {c['n_motif_box']} kutu / {c['n_motif_img']} kilim")
    if args.dry_run:
        return 0
    out: Path = args.out
    card = Template(CARD_TEMPLATE.read_text(encoding="utf-8")).substitute(c)
    if "<" in card:      # Kaggle açıklamayı ilk "<" karakterinde keser (HTML etiketi sanıyor)
        raise SystemExit("Kartta '<' karakteri var; Kaggle açıklamayı orada keser. {..} kullanın.")
    meta_json = kaggle_metadata(card, args.kullanici)
    if args.yalniz_kart:
        if not (out / "CREDITS.csv").exists():
            raise SystemExit(f"Paket bulunamadı: {out}")
        (out / "README.md").write_text(card, encoding="utf-8")
        (out / "dataset-metadata.json").write_text(json.dumps(meta_json, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Kart ve Kaggle bilgileri yenilendi: {out}")
        return 0
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"Hedef klasör boş değil: {out} (üzerine yazılmaz; başka --out verin)")
    for src, dst in plan["copies"]:
        target = out / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    write_csv_rows(out / "metadata.csv", plan["meta"], META_COLUMNS)
    write_csv_rows(out / "CREDITS.csv", plan["credits"], CREDIT_COLUMNS)
    write_csv_rows(out / "synthetic" / "synthetic_index.csv", plan["syn"], plan["syn_cols"])
    write_csv_rows(out / "synthetic" / "coklu_index.csv", plan["multi"], plan["multi_cols"])
    for name, rows in plan["ann"].items():
        write_csv_rows(out / "annotations" / f"{name}.csv", rows, list(rows[0].keys()))
    (out / "README.md").write_text(card, encoding="utf-8")
    (out / "LICENSE.txt").write_text(LICENSE_TEXT, encoding="utf-8")
    (out / "dataset-metadata.json").write_text(json.dumps(meta_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Yazıldı: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
