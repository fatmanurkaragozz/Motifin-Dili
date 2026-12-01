#!/usr/bin/env python3
"""The Met Open Access API'den Anadolu kilimi aday listesi çıkarır. GÖRSEL İNDİRMEZ.

Yalnızca nesne metadata'sı okunur. Aday olabilmesi için nesnenin `isPublicDomain=true` (CC0) olması
ve API'de görselinin bulunması gerekir.

API notu: `/public/collection/v1/search` 2026-10-01'de kapatıldı. Arama `v1.1/search` ile, offset ve
limit kullanılarak sayfa sayfa yapılır. Nesne ayrıntısı `v1/objects/{id}` uç noktasından alınır.

Çıktılar:
    kilim_dataset/candidates/candidates_met.csv
    kilim_dataset/candidates/onizleme_met.html   (küçük resimler tarayıcıda Met sunucusundan yüklenir)

Kullanım:
    python scripts/collect_met.py                       # tam koşu
    python scripts/collect_met.py --dry-run             # ilk terim, 10 nesne; dosya yazmaz

Ön etiket kuralları Commons ile aynıdır (docs/kararlar.md K-005, K-015).
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.collect_commons import (KILIM_PATTERNS, MIXED_RE, STATUS_ORDER, TR_RE,  # noqa: E402
                                     matches, write_preview)
from src.config import CANDIDATES_DIR, DatasetConfig, user_agent  # noqa: E402
from src.io_utils import write_csv_rows  # noqa: E402
from src.text_utils import fold, suggest_region  # noqa: E402

API = "https://collectionapi.metmuseum.org/public/collection"
SEARCH_URL = f"{API}/v1.1/search"
OBJECT_URL = f"{API}/v1/objects/{{}}"

# Met kayıtlarında kilim çoğunlukla teknikle tanımlanır ("slit-tapestry weave"), başlıkta geçmeyebilir.
SEARCH_TERMS = [
    "kilim", "Anatolian kilim", "Turkish kilim", "flatweave Anatolia", "slit-tapestry Turkey",
    "slit tapestry Anatolia", "cicim", "Konya kilim",
]
# Kilim/düz dokuma işareti: Commons listesine Met'in teknik terimleri eklenir.
# Güçlü terimler tek başına yeter. Zayıf terimler Osmanlı ipeklilerinde de geçtiği için yalnızca
# halı/kilim sınıfındaki nesnede sayılır.
MET_KILIM_PATTERNS = KILIM_PATTERNS + [r"slit[- ]?tapestry\w*", r"flat[- ]?woven", r"jijim"]
WEAK_KILIM_PATTERNS = [r"tapestry[- ]weave\w*", r"tapestry[- ]woven", r"weft[- ]faced",
                       r"brocaded", r"weft[- ]wrapp\w*", r"soumak\w*"]
RUG_CLASS_PATTERNS = [r"rugs?", r"carpets?", r"kilims?", r"flatweaves?"]
PILE_PATTERNS = [r"pile", r"knotted", r"knot\w*"]


def _compile(patterns: list[str]) -> re.Pattern:
    return re.compile(r"\b(" + "|".join(patterns) + r")\b")


MET_KILIM_RE, PILE_RE = _compile(MET_KILIM_PATTERNS), _compile(PILE_PATTERNS)
WEAK_KILIM_RE, RUG_CLASS_RE = _compile(WEAK_KILIM_PATTERNS), _compile(RUG_CLASS_PATTERNS)

COLUMNS = [
    "object_id", "baslik", "nesne_adi", "sayfa_url", "orijinal_url", "kucuk_url",
    "ek_gorsel_sayisi", "ek_gorseller", "boyut_bayt", "lisans", "paylasilabilir",
    "departman", "siniflandirma", "kultur", "cografya", "tarih", "teknik", "olculer", "kredi",
    "envanter_no", "bulundugu_yer", "sorgu_tarihi", "tr_isareti", "karisik_koken_isareti",
    "kilim_isareti", "bolge_onerisi", "on_durum", "on_durum_nedeni",
]


class RequestBudgetExceeded(Exception):
    """`--max-requests` sınırına ulaşıldı."""


class MetClient:
    """Nazik istemci: sabit bekleme, 429/5xx'te Retry-After'a uyan üstel geri çekilme, istek bütçesi."""

    def __init__(self, cfg: DatasetConfig, delay_s: float, max_requests: int | None):
        self.cfg, self.delay_s, self.max_requests = cfg, delay_s, max_requests
        self.request_count = 0
        self._last = 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = f"{user_agent()} python-requests/{requests.__version__}"

    def request(self, method: str, url: str, params: dict | None = None) -> requests.Response | None:
        """Yanıtı döndürür; 404 ise None. Başarısız denemelerden sonra istisna fırlatır."""
        for attempt in range(self.cfg.max_retries):
            if self.max_requests is not None and self.request_count >= self.max_requests:
                raise RequestBudgetExceeded
            wait = self.delay_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.request_count += 1
            try:
                resp = self.session.request(method, url, params=params, timeout=self.cfg.timeout_s,
                                            allow_redirects=True)
            except requests.RequestException as exc:
                self._backoff(attempt, f"bağlantı hatası: {exc}")
                continue
            if resp.status_code == 404:
                return None
            if resp.status_code == 429 or resp.status_code >= 500:
                self._backoff(attempt, f"HTTP {resp.status_code}", resp.headers.get("Retry-After"))
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError(f"{self.cfg.max_retries} denemede yanıt alınamadı: {url} {params}")

    def get_json(self, url: str, params: dict | None = None) -> dict | None:
        resp = self.request("GET", url, params)
        return resp.json() if resp is not None else None

    def _backoff(self, attempt: int, reason: str, retry_after: str | None = None) -> None:
        delay = 5 * 2 ** attempt
        if retry_after and retry_after.isdigit():
            delay = max(delay, int(retry_after))
        print(f"  ! {reason}; {delay} sn bekleniyor (deneme {attempt + 1})", file=sys.stderr)
        time.sleep(delay)


def search(client: MetClient, term: str, cap: int, found: dict[int, list[str]],
           page_size: int = 100) -> int:
    """`v1.1/search` sonuçlarını sayfa sayfa toplar; terim başına en çok `cap` nesne."""
    offset, total = 0, None
    while offset < cap and (total is None or offset < total):
        data = client.get_json(SEARCH_URL, {"q": term, "hasImages": "true",
                                            "limit": min(page_size, cap - offset),
                                            "offset": offset}) or {}
        total = int(data.get("total") or 0)
        ids = data.get("objectIDs") or []
        for oid in ids:
            found.setdefault(int(oid), []).append(f"ara:{term}")
        if not ids:
            break
        offset += len(ids)
    print(f"- ara:{term!r}: toplam {total}, alınan {min(offset, cap)}", flush=True)
    return total or 0


def classify(row: dict, public: bool, has_image: bool, text: str) -> tuple[str, str]:
    """(on_durum, neden). Sıra: lisans → görsel → kilim tekniği → köken."""
    if not public:
        return "ele", "kamu malı değil (Open Access dışında, görsel API'de yok)"
    if not has_image:
        return "ele", "kamu malı ama API'de görsel yok"
    if not row["kilim_isareti"]:
        if PILE_RE.search(text):
            return "ele", "düğümlü/havlı halı (kilim tekniği yok)"
        return "ele", "kilim/düz dokuma işareti yok"
    if row["karisik_koken_isareti"]:
        return "belirsiz", f"karışık köken işareti: {row['karisik_koken_isareti']}"
    if not row["tr_isareti"]:
        return "belirsiz", "Türk/Anadolu işareti yok"
    note = "teknikte düğüm/hav da geçiyor, karma teknik olabilir" if PILE_RE.search(text) else ""
    return "aday", note


def build_row(obj: dict, sources: list[str], today: str) -> dict:
    geo = ", ".join(v for v in (obj.get(k, "") for k in
                                ("city", "locale", "subregion", "region", "state", "country"))
                    if v)
    extra = obj.get("additionalImages") or []
    public = bool(obj.get("isPublicDomain"))
    row = {
        "object_id": obj["objectID"],
        "baslik": obj.get("title", ""),
        "nesne_adi": obj.get("objectName", ""),
        "sayfa_url": obj.get("objectURL", ""),
        "orijinal_url": obj.get("primaryImage", ""),
        "kucuk_url": obj.get("primaryImageSmall", ""),
        "ek_gorsel_sayisi": len(extra),
        "ek_gorseller": " | ".join(extra[:10]),
        "boyut_bayt": "",
        "lisans": "CC0 1.0 (Met Open Access)" if public else "kısıtlı",
        "paylasilabilir": "evet" if public else "hayır",
        "departman": obj.get("department", ""),
        "siniflandirma": obj.get("classification", ""),
        "kultur": obj.get("culture", ""),
        "cografya": f"{obj.get('geographyType', '')}: {geo}".strip(": ") if geo else "",
        "tarih": obj.get("objectDate", ""),
        "teknik": obj.get("medium", ""),
        "olculer": re.sub(r"\s+", " ", obj.get("dimensions", "")),
        "kredi": obj.get("creditLine", ""),
        "envanter_no": obj.get("accessionNumber", ""),
        "bulundugu_yer": " | ".join(sources),
        "sorgu_tarihi": today,
    }
    # Arama terimi kanıt değildir; yalnızca nesnenin kendi alanları kullanılır.
    origin_text = fold(" ".join([row["baslik"], row["nesne_adi"], row["kultur"], geo]))
    tech_text = fold(" ".join([row["baslik"], row["nesne_adi"], row["teknik"],
                               row["siniflandirma"]]))
    row["tr_isareti"] = ";".join(matches(TR_RE, origin_text))
    row["karisik_koken_isareti"] = ";".join(matches(MIXED_RE, origin_text))
    kilim = matches(MET_KILIM_RE, tech_text)
    if RUG_CLASS_RE.search(fold(row["nesne_adi"] + " " + row["siniflandirma"])):
        kilim += matches(WEAK_KILIM_RE, tech_text)
    row["kilim_isareti"] = ";".join(kilim)
    region, _ = suggest_region(origin_text)
    row["bolge_onerisi"] = region
    row["on_durum"], row["on_durum_nedeni"] = classify(
        row, public, bool(row["orijinal_url"]), tech_text)
    return row


def fill_sizes(client: MetClient, rows: list[dict]) -> None:
    """Aday/belirsiz satırlar için görsel boyutunu HEAD isteğiyle öğrenir (indirme yapmaz)."""
    for r in rows:
        if r["on_durum"] in ("aday", "belirsiz") and r["orijinal_url"]:
            resp = client.request("HEAD", r["orijinal_url"])
            if resp is not None:
                r["boyut_bayt"] = int(resp.headers.get("Content-Length") or 0) or ""


def preview_rows(rows: list[dict]) -> list[dict]:
    """Satırları Commons önizleme şablonunun sütun adlarına eşler."""
    out = []
    for r in rows:
        out.append({
            "pageid": r["object_id"], "dosya_adi": f"{r['baslik']} ({r['tarih']})",
            "sayfa_url": r["sayfa_url"], "thumb_url": r["kucuk_url"],
            "genislik": "?", "yukseklik": "?",
            "lisans": f"{r['lisans']} · {r['cografya'] or r['kultur'] or 'köken yok'}",
            "on_durum": r["on_durum"],
            "on_durum_nedeni": "; ".join(x for x in (r["on_durum_nedeni"],
                                                     f"teknik: {r['teknik']}") if x),
            "tr_isareti": r["tr_isareti"], "karisik_koken_isareti": r["karisik_koken_isareti"],
        })
    return out


def print_summary(rows: list[dict], client: MetClient) -> None:
    status = Counter(r["on_durum"] for r in rows)
    aday = [r for r in rows if r["on_durum"] == "aday"]
    print("\n=== ÖZET ===")
    print(f"API isteği: {client.request_count} · tekil nesne: {len(rows)}")
    print("Ön durum: " + ", ".join(f"{s}={status.get(s, 0)}" for s in STATUS_ORDER if s in status))
    print("Ele nedenleri:")
    for s, n in Counter(r["on_durum_nedeni"] for r in rows if r["on_durum"] == "ele").most_common():
        print(f"  {n:4d}  {s}")
    print("Köken (aday + belirsiz):")
    for s, n in Counter(r["cografya"] or r["kultur"] or "—" for r in rows
                        if r["on_durum"] in ("aday", "belirsiz")).most_common(15):
        print(f"  {n:4d}  {s}")
    total = sum(int(r["boyut_bayt"] or 0) for r in aday)
    extra = sum(int(r["ek_gorsel_sayisi"]) for r in aday)
    print("\n=== İNDİRME ÖNERİSİ (onay bekliyor; indirme yapılmadı) ===")
    print(f"on_durum=aday: {len(aday)} nesne, ana görseller ~{total / 1e6:.0f} MB, lisans CC0")
    print(f"Bu nesnelerin ek görselleri (detay/arka yüz): {extra}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true", help="İlk terim, 10 nesne; dosya yazmaz")
    p.add_argument("--max-requests", type=int, default=None, help="Toplam istek üst sınırı")
    p.add_argument("--per-term", type=int, default=200, help="Terim başına en çok nesne")
    p.add_argument("--delay", type=float, default=1.0, help="İstekler arası bekleme (sn)")
    p.add_argument("--no-sizes", action="store_true", help="HEAD ile boyut sorgulama")
    p.add_argument("--out-dir", type=Path, default=CANDIDATES_DIR)
    args = p.parse_args(argv)

    client = MetClient(DatasetConfig(), args.delay, args.max_requests)
    print(f"User-Agent: {client.session.headers['User-Agent']}")
    terms = SEARCH_TERMS[:1] if args.dry_run else SEARCH_TERMS
    found: dict[int, list[str]] = {}
    objects: dict[int, dict] = {}
    try:
        for term in terms:
            search(client, term, args.per_term, found)
        ids = sorted(found)[:10] if args.dry_run else sorted(found)
        print(f"- {len(ids)} tekil nesnenin ayrıntısı alınıyor...", flush=True)
        for i, oid in enumerate(ids, 1):
            obj = client.get_json(OBJECT_URL.format(oid))
            if obj and obj.get("objectID"):
                objects[oid] = obj
            if i % 25 == 0:
                print(f"  {i}/{len(ids)}", flush=True)
    except RequestBudgetExceeded:
        print(f"! --max-requests={args.max_requests} sınırına ulaşıldı; eldeki sonuçlarla devam.",
              file=sys.stderr)

    today = date.today().isoformat()
    rows = [build_row(objects[oid], found[oid], today) for oid in found if oid in objects]
    rows.sort(key=lambda r: (STATUS_ORDER.index(r["on_durum"]), r["object_id"]))

    if args.dry_run:
        for r in rows:
            print(f"  [{r['on_durum']}] {r['object_id']} {r['baslik']} | {r['cografya']} | "
                  f"{r['teknik'][:60]} | {r['lisans']} | {r['on_durum_nedeni']}")
        print(f"(dry-run) {len(found)} nesne bulundu, {len(rows)} ayrıntı, "
              f"{client.request_count} istek. Dosya yazılmadı.")
        return 0

    if not args.no_sizes:
        try:
            fill_sizes(client, rows)
        except RequestBudgetExceeded:
            print("! istek sınırı: bazı boyutlar boş kaldı", file=sys.stderr)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.out_dir / "candidates_met.csv"
    html_path = args.out_dir / "onizleme_met.html"
    write_csv_rows(csv_path, rows, COLUMNS)
    write_preview(html_path, preview_rows(rows), heading="Met kilim adayları")
    print_summary(rows, client)
    print(f"\nYazıldı: {csv_path.relative_to(ROOT)}\nYazıldı: {html_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
