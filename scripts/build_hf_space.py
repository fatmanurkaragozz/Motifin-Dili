"""Hugging Face Spaces'e yüklenecek "kilimini yorumlat" API klasörünü hazırlar (kararlar K-027).

outputs/hf_space/ altına yalnız API'nin ihtiyacı olanlar kopyalanır: işlem hattı kodu (run_pipeline.py, src/,
server/), bilgi tabanı, klasik motif modeli, LICENSE ve deploy/hf_space/ şablonları (Dockerfile,
requirements.txt, README.md). Veri seti görselleri, satıcı kayıtları ve web arayüzü kopyalanmaz.

Kullanım:
    python scripts/build_hf_space.py                  # izinli köken git origin'den: https://<kullanici>.github.io
    python scripts/build_hf_space.py --koken https://ornek.github.io --muze https://ornek.github.io/Depo/

Yükleme (Hugging Face'e giriş yaptıktan sonra):
    hf upload <hf-kullanici>/motifin-dili outputs/hf_space . --repo-type space
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "hf_space"
TEMPLATE = ROOT / "deploy" / "hf_space"
MODEL = ROOT / "outputs" / "model" / "motif_knn.joblib"
FILES = ["run_pipeline.py", "LICENSE", "data/bilgi_tabani.json", "server/__init__.py", "server/app.py"]


def github_defaults() -> tuple[str, str, str]:
    """origin adresinden (https://github.com/<sahip>/<depo>.git) köken, müze ve depo adresi."""
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout.strip()
    m = re.match(r"https://github\.com/([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        sys.exit(f"origin bir GitHub https adresi değil: {url}; --koken ve --muze verin.")
    owner, repo = m.groups()
    return f"https://{owner.lower()}.github.io", f"https://{owner.lower()}.github.io/{repo}/", f"https://github.com/{owner}/{repo}"


def origin_of(url: str) -> str:
    u = urlparse(url)
    if u.scheme != "https" or not u.netloc or u.path not in ("", "/"):
        sys.exit(f"--koken yalnız https://alan.adi biçiminde olmalı: {url!r}")
    return f"https://{u.netloc}"


def main() -> int:
    koken, muze, repo = github_defaults()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--koken", default=koken, help=f"tarayıcı çağrısına izin verilen site (varsayılan {koken})")
    p.add_argument("--muze", default=muze, help=f"müze sitesinin adresi (varsayılan {muze})")
    a = p.parse_args()
    koken = origin_of(a.koken)
    if not MODEL.exists():
        sys.exit(f"Motif modeli yok: {MODEL}; önce scripts/train_motifs.py çalıştırın.")

    shutil.rmtree(OUT, ignore_errors=True)
    for rel in FILES:
        (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, OUT / rel)
    (OUT / "src").mkdir()
    for f in sorted((ROOT / "src").glob("*.py")):
        shutil.copy2(f, OUT / "src" / f.name)
    (OUT / "outputs" / "model").mkdir(parents=True)
    shutil.copy2(MODEL, OUT / "outputs" / "model" / MODEL.name)
    for f in TEMPLATE.iterdir():
        text = f.read_text(encoding="utf-8")
        text = text.replace("__KOKEN__", koken).replace("__MUZE__", a.muze).replace("__REPO__", repo)
        (OUT / f.name).write_text(text, encoding="utf-8")

    files = [f for f in OUT.rglob("*") if f.is_file()]
    size = sum(f.stat().st_size for f in files) / 1e6
    print(f"Space klasörü hazır: {OUT} · {len(files)} dosya · {size:.1f} MB · izinli köken {koken}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
