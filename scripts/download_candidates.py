#!/usr/bin/env python3
"""Onaylanan Commons adaylarını `kilim_dataset/raw/` altına indirir.

Wikimedia, orijinal dosyaların toplu indirilmesini HTTP 429 ile engelliyor ve
standart küçük resim genişliklerinin (960/1280/1920/3840 px) kullanılmasını istiyor
(https://www.mediawiki.org/wiki/Common_thumbnail_sizes). Bu yüzden varsayılan
varyant `thumb`: 1920 px genişlik. Kısa kenarı bu genişlikte 800 px'in altına düşen
çok yatay kilimlerde 3840 px kullanılır. Orijinali daha dar olan dosya olduğu gibi iner.
Gerekçe: docs/kararlar.md K-007.

Güvenlik kuralları:
- Var olan dosyanın üzerine ASLA yazmaz; dosya varsa atlar.
- Önce `.part` dosyasına yazar, boyut doğrulanınca son adına taşır (yarım dosya kalmaz).
- Her dosyanın varyantı, URL'si, sha256'sı ve tarihi `candidates/downloads_commons.csv`'ye yazılır.
- İstekler arası bekleme, User-Agent, 429/5xx için `Retry-After`'a uyan geri çekilme.

Kullanım:
    python scripts/download_candidates.py                    # on_durum=aday olanların hepsi
    python scripts/download_candidates.py --limit 2          # deneme
    python scripts/download_candidates.py --pageids 123,456  # belirli dosyalar
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.collect_commons import CommonsClient  # noqa: E402
from src.config import CANDIDATES_DIR, RAW_DIR, DatasetConfig, user_agent  # noqa: E402
from src.io_utils import read_csv_rows, write_csv_rows  # noqa: E402

LOG_COLUMNS = ["pageid", "dosya", "varyant", "genislik", "yukseklik", "indirilen_url",
               "boyut_bayt", "sha256", "indirme_tarihi", "sonuc"]
STANDARD_WIDTHS = (1920, 3840)  # Wikimedia standart küçük resim genişlikleri
FALLBACK_WIDTHS = (1280, 960)   # orijinali dar olanlar için (kısa kenar ≥800 kalmak şartıyla)


def resolve_targets(rows: list[dict], variant: str, cfg: DatasetConfig,
                    delay: float) -> dict[str, dict]:
    """Her pageid için indirilecek URL, varyant ve beklenen boyutlar."""
    targets = {}
    if variant == "original":
        for r in rows:
            targets[r["pageid"]] = {"url": r["orijinal_url"], "varyant": "orijinal",
                                    "w": r["genislik"], "h": r["yukseklik"],
                                    "size": int(r["boyut_bayt"] or 0)}
        return targets

    client = CommonsClient(cfg, delay, max_requests=None)
    pending = [r["pageid"] for r in rows]
    for width in STANDARD_WIDTHS:
        still_small = []
        for i in range(0, len(pending), 50):
            batch = pending[i:i + 50]
            data = client.get({"action": "query", "pageids": "|".join(batch), "prop": "imageinfo",
                               "iiprop": "url|size", "iiurlwidth": str(width)})
            for page in data["query"]["pages"]:
                info = (page.get("imageinfo") or [{}])[0]
                pid = str(page["pageid"])
                tw, th = int(info.get("thumbwidth") or 0), int(info.get("thumbheight") or 0)
                is_original = tw >= int(info.get("width") or 0)
                target = {"url": info.get("url") if is_original else info.get("thumburl"),
                          "varyant": "orijinal" if is_original else f"thumb{width}",
                          "w": info.get("width") if is_original else tw,
                          "h": info.get("height") if is_original else th,
                          "size": int(info.get("size") or 0) if is_original else 0}
                targets[pid] = target
                if (not is_original and min(tw, th) < cfg.min_short_edge
                        and width != STANDARD_WIDTHS[-1]):
                    still_small.append(pid)
        pending = still_small
        if not pending:
            break

    # Orijinali 1920 px'ten dar olanlar orijinal URL'ye düşer ve bu yine 429 + 10 dk yasak getirir.
    # Kısa kenar ≥800 kaldığı sürece daha küçük standart genişlikleri dene.
    originals = [pid for pid, t in targets.items() if t["varyant"] == "orijinal"]
    for width in FALLBACK_WIDTHS:
        remaining = []
        for i in range(0, len(originals), 50):
            batch = originals[i:i + 50]
            data = client.get({"action": "query", "pageids": "|".join(batch), "prop": "imageinfo",
                               "iiprop": "url|size", "iiurlwidth": str(width)})
            for page in data["query"]["pages"]:
                info = (page.get("imageinfo") or [{}])[0]
                pid = str(page["pageid"])
                tw, th = int(info.get("thumbwidth") or 0), int(info.get("thumbheight") or 0)
                if tw < int(info.get("width") or 0) and min(tw, th) >= cfg.min_short_edge:
                    targets[pid] = {"url": info.get("thumburl"), "varyant": f"thumb{width}",
                                    "w": tw, "h": th, "size": 0}
                else:
                    remaining.append(pid)
        originals = remaining
        if not originals:
            break
    return targets


def local_name(pageid: str, url: str, suffix: str = "") -> str:
    ext = Path(urlparse(url).path).suffix.lower() or ".jpg"
    return f"commons_{pageid}{suffix}{ext}"


def download(session: requests.Session, url: str, dest: Path, expected_size: int,
             cfg: DatasetConfig) -> str:
    """Dosyayı `.part` üzerinden indirir, sha256 döndürür. Hata durumunda istisna fırlatır."""
    part = dest.with_name(dest.name + ".part")
    for attempt in range(cfg.max_retries):
        try:
            with session.get(url, stream=True, timeout=60) as resp:
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry = resp.headers.get("Retry-After", "")
                    delay = max(5 * 2 ** attempt, int(retry) if retry.isdigit() else 0)
                    print(f"    ! HTTP {resp.status_code}; {delay} sn bekleniyor", flush=True)
                    time.sleep(delay)
                    continue
                resp.raise_for_status()
                expected = expected_size or int(resp.headers.get("Content-Length") or 0)
                sha = hashlib.sha256()
                with open(part, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        sha.update(chunk)
            size = part.stat().st_size
            if expected and size != expected:
                part.unlink()
                print(f"    ! boyut uyuşmadı ({size} ≠ {expected}), tekrar", flush=True)
                time.sleep(5 * 2 ** attempt)
                continue
            if dest.exists():  # bu arada oluşmuşsa bile üzerine yazma
                part.unlink()
                raise FileExistsError(dest)
            part.rename(dest)
            return sha.hexdigest()
        except requests.RequestException as exc:
            part.unlink(missing_ok=True)
            print(f"    ! bağlantı hatası: {exc}; tekrar", flush=True)
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"{cfg.max_retries} denemede indirilemedi")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Commons adaylarını raw/ altına indirir.")
    p.add_argument("--candidates", type=Path, default=CANDIDATES_DIR / "candidates_commons.csv")
    p.add_argument("--status", default="aday", help="İndirilecek on_durum değerleri (virgülle)")
    p.add_argument("--pageids", default="", help="Yalnızca bu pageid'ler (virgülle)")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--variant", choices=["thumb", "original"], default="thumb",
                   help="thumb: Wikimedia standart genişliği (önerilen); original: orijinal dosya")
    p.add_argument("--delay", type=float, default=3.0, help="İndirmeler arası bekleme (sn)")
    p.add_argument("--suffix", default="",
                   help="Dosya adı eki (ör. _orijinal). Daha büyük sürümü eski dosyanın üzerine "
                        "yazmadan yanına indirir; kayıt yeni dosyayı gösterir, eski dosya kalır.")
    args = p.parse_args(argv)

    cfg = DatasetConfig()
    rows = read_csv_rows(args.candidates)
    if args.pageids:
        wanted = {s.strip() for s in args.pageids.split(",") if s.strip()}
        rows = [r for r in rows if r["pageid"] in wanted]
    else:
        statuses = {s.strip() for s in args.status.split(",")}
        rows = [r for r in rows if r["on_durum"] in statuses]
    rows = rows[: args.limit] if args.limit else rows

    log_path = CANDIDATES_DIR / "downloads_commons.csv"
    log = {r["pageid"]: r for r in read_csv_rows(log_path)} if log_path.exists() else {}
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # Zaten inmiş olanlar için URL çözümlemeye gerek yok
    existing = {f.stem.removeprefix("commons_").removesuffix(args.suffix)
                for f in RAW_DIR.glob(f"commons_*{args.suffix}.*")
                if not f.name.endswith(".part")}
    todo = [r for r in rows if r["pageid"] not in existing]
    print(f"{len(rows)} dosya: {len(rows) - len(todo)} zaten var, {len(todo)} indirilecek "
          f"(varyant: {args.variant})", flush=True)
    targets = resolve_targets(todo, args.variant, cfg, cfg.request_delay_s) if todo else {}
    variants: dict[str, int] = {}
    for t in targets.values():
        variants[t["varyant"]] = variants.get(t["varyant"], 0) + 1
    print(f"Varyant dağılımı: {variants}", flush=True)

    session = requests.Session()
    session.headers["User-Agent"] = f"{user_agent()} python-requests/{requests.__version__}"
    counts = {"indirildi": 0, "hata": 0}
    last = 0.0
    for i, r in enumerate(todo, 1):
        pid = r["pageid"]
        t = targets.get(pid)
        if not t or not t["url"]:
            print(f"[{i}/{len(todo)}] {pid}: URL çözülemedi, atlandı", flush=True)
            counts["hata"] += 1
            continue
        name = local_name(pid, t["url"], args.suffix)
        dest = RAW_DIR / name
        wait = args.delay - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.monotonic()
        try:
            sha = download(session, t["url"], dest, t["size"], cfg)
            result = "indirildi"
            print(f"[{i}/{len(todo)}] {name} {t['varyant']} {t['w']}x{t['h']} "
                  f"{dest.stat().st_size / 1e6:.1f} MB ✓", flush=True)
        except Exception as exc:  # tek dosyanın hatası tüm koşuyu durdurmasın
            sha, result = "", f"hata: {exc}"
            print(f"[{i}/{len(todo)}] {name} HATA: {exc}", flush=True)
        counts["indirildi" if result == "indirildi" else "hata"] += 1
        log[pid] = {"pageid": pid, "dosya": name, "varyant": t["varyant"], "genislik": t["w"],
                    "yukseklik": t["h"], "indirilen_url": t["url"],
                    "boyut_bayt": dest.stat().st_size if dest.exists() else "",
                    "sha256": sha, "indirme_tarihi": date.today().isoformat(), "sonuc": result}
        write_csv_rows(log_path, log.values(), LOG_COLUMNS)  # her dosyadan sonra kaydet

    print(f"\nBitti: {counts}. Kayıt: {log_path.relative_to(ROOT)}", flush=True)
    return 0 if counts["hata"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
