"""Sanal müzenin GitHub Pages kopyasını hazırlar; istenirse gh-pages dalına yayınlar (kararlar K-027).

Ana dalda görseller yoktur (K-001): web/data/img ve web/data/svg yerelde export_museum.py ile üretilir.
Bu betik web/ klasörünü görselleriyle birlikte outputs/site/ altına kopyalar ve "yorumlat" için ayrı
sunucunun adresini js/ayar.js dosyasına yazar. --api verilmezse site sunucusuzdur: müze çalışır,
"yorumlat" düğmesi gösterilmez (yalnız yerel sürümde vardır). Yayın, yalnız bu kopyayı içeren tek commit'lik ayrı bir
gh-pages dalıdır; ana dalın geçmişine görsel girmez.

Kullanım:
    python scripts/build_site.py --yayinla                                                  # sunucusuz
    python scripts/build_site.py --api https://<kullanici>-motifin-dili.hf.space
    python scripts/build_site.py --api https://<kullanici>-motifin-dili.hf.space --yayinla   # gh-pages'e it
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "outputs" / "site"
DAL = "gh-pages"


def check_api(api: str) -> str:
    u = urlparse(api)
    yerel = u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")    # yalnız yerel deneme için
    if (u.scheme != "https" and not yerel) or not u.netloc or u.path not in ("", "/") or u.query or u.fragment:
        sys.exit(f"--api yalnız https://alan.adi biçiminde olmalı: {api!r}")
    return f"{u.scheme}://{u.netloc}"


def check_assets() -> int:
    """kilims.json'daki her görsel ve SVG yerelde var mı? Eksikse yayın yapılmaz."""
    data = json.loads((WEB / "data" / "kilims.json").read_text(encoding="utf-8"))
    missing = [p for k in data["kilimler"] for p in (k["gorsel"], k["gorsel_mobil"], k["svg"])
               if not (WEB / p).is_file()]
    if missing:
        sys.exit(f"{len(missing)} dosya eksik (ör. {missing[0]}); önce scripts/export_museum.py çalıştırın.")
    bad = [k["id"] for k in data["kilimler"] if not k["id"].startswith("commons_")]
    if bad:
        sys.exit(f"Müzede Commons dışı kilim var, yayınlanamaz: {bad}")
    return len(data["kilimler"])


def build(api: str | None) -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(WEB, OUT, ignore=shutil.ignore_patterns(".DS_Store"))
    ayar = OUT / "js" / "ayar.js"
    value = f"'{api}'" if api else "null"
    text, n = re.subn(r"export const API_TABANI = '[^']*';", f"export const API_TABANI = {value};",
                      ayar.read_text(encoding="utf-8"))
    if n != 1:
        sys.exit("js/ayar.js içinde API_TABANI satırı bulunamadı.")
    ayar.write_text(text, encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")     # Jekyll işlemesin; dosyalar olduğu gibi sunulsun


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def publish() -> None:
    """outputs/site/ içeriğini tek commit'lik gh-pages dalı olarak origin'e iter (eski dal yerine geçer)."""
    remote = git("remote", "get-url", "origin", cwd=ROOT)
    source = git("rev-parse", "--short", "HEAD", cwd=ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "site"
        shutil.copytree(OUT, work)
        git("init", "-q", "-b", DAL, cwd=work)
        git("add", "-A", cwd=work)
        git("commit", "-q", "-m", f"Sanal müze yayını (ana dal {source})", cwd=work)
        subprocess.run(["git", "push", "--force", remote, f"{DAL}:{DAL}"], cwd=work, check=True)
    print(f"Yayınlandı: {remote} → {DAL} (ana dal {source})")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api", help="'Kilimini yorumlat' sunucusunun adresi (https://...); yoksa sunucusuz site")
    p.add_argument("--yayinla", action="store_true", help="kopyayı origin'deki gh-pages dalına it")
    a = p.parse_args()
    api = check_api(a.api) if a.api else None
    n = check_assets()
    build(api)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"Site hazır: {OUT} · {n} kilim · {size:.1f} MB · API {api or 'yok (yalnız müze)'}")
    if a.yayinla:
        publish()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
