#!/usr/bin/env python3
"""Toplu koşu: veri setindeki her görseli işlem hattından geçirir, özet tablo yazar (plan Adım 11).

Her görsel `run_pipeline.main` ile işlenir (çıktılar `outputs/toplu/<id>/`); ardından aşamaların
yazdığı JSON'lardan özet satırı derlenir. Bir görselin hatası koşuyu durdurmaz.

Çıktı: outputs/toplu_ozet.csv (id, tür, kaynak, mod, kilim sayısı, K, bileşen, motif, süre, hata)

Kullanım (makine ısınmasın diye az çekirdekle):
    OMP_NUM_THREADS=3 nice -n 15 python scripts/batch_run.py [--limit 5] [--tur oblique] [--yeniden]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run_pipeline  # noqa: E402
from src.config import DATASET_DIR, METADATA_CSV, OUTPUTS_DIR  # noqa: E402
from src.io_utils import read_csv_rows, write_csv_rows  # noqa: E402

COLUMNS = ["id", "tur", "kaynak", "mod", "kilim_sayisi", "k", "bilesen", "motif", "motif_siniflari",
           "sure_s", "hata"]


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def summarize(out: Path) -> dict:
    """Bir görselin çıktı klasöründen özet; çoklu kilimde k<n>/ alt klasörleri toplanır."""
    dirs = sorted(p for p in out.glob("k*") if p.is_dir()) or [out]
    modes, ks, comps, motifs, classes = [], [], 0, 0, {}
    for d in dirs:
        modes.append(_json(d / "perspektif.json").get("mod", ""))
        q = _json(d / "kuantalama.json")
        if q:
            ks.append(q.get("k"))
        comps += _json(d / "morfoloji.json").get("bilesen_sayisi", 0)
        for t in _json(d / "motifler.json").get("tespit", []):
            motifs += 1
            classes[t["sinif"]] = classes.get(t["sinif"], 0) + 1
    return {"mod": "+".join(modes), "kilim_sayisi": len(dirs), "k": "/".join(str(k) for k in ks),
            "bilesen": comps, "motif": motifs,
            "motif_siniflari": ";".join(f"{c}:{n}" for c, n in sorted(classes.items(), key=lambda kv: -kv[1]))}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--tur", default="", help="Yalnız bu tür (frontal/oblique/kismi)")
    p.add_argument("--yeniden", action="store_true",
                   help="Hatasız bitmiş görselleri de yeniden işle (özet satırları sırayla yenilenir)")
    args = p.parse_args(argv)
    rows = [r for r in read_csv_rows(METADATA_CSV) if not args.tur or r["tur"] == args.tur]
    rows = rows[: args.limit] if args.limit else rows
    out_csv = OUTPUTS_DIR / "toplu_ozet.csv"
    done = {r["id"]: r for r in read_csv_rows(out_csv)} if out_csv.exists() else {}
    results = list(done.values())
    for i, r in enumerate(rows, 1):
        if not args.yeniden and r["id"] in done and not done[r["id"]].get("hata"):
            continue
        oid = f"toplu/{r['id']}"
        t0 = time.perf_counter()
        rec = {"id": r["id"], "tur": r["tur"], "kaynak": "satici" if r["id"].startswith("elle_") else "commons"}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                run_pipeline.main(["--image", str(DATASET_DIR / r["dosya"]), "--id", oid])
            rec.update(summarize(OUTPUTS_DIR / oid))
            rec["hata"] = ""
        except Exception as exc:  # bir görselin hatası koşuyu durdurmasın
            rec["hata"] = f"{type(exc).__name__}: {exc}"[:200]
        rec["sure_s"] = round(time.perf_counter() - t0, 1)
        results = [x for x in results if x["id"] != r["id"]] + [rec]
        write_csv_rows(out_csv, results, COLUMNS)              # her görselden sonra kaydet
        print(f"[{i}/{len(rows)}] {r['id']} {rec.get('mod', '')} motif={rec.get('motif', '')} "
              f"{rec['sure_s']}s {rec['hata']}", flush=True)
    print(f"Yazıldı: {out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
