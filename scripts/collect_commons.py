#!/usr/bin/env python3
"""Wikimedia Commons'tan Anadolu kilimi aday listesi çıkarır. GÖRSEL İNDİRMEZ.

Yalnızca API'den metadata (boyut, lisans, açıklama, kategori) okunur.

Çıktılar:
    kilim_dataset/candidates/candidates_commons.csv
    kilim_dataset/candidates/onizleme_commons.html   (tarayıcıda açılınca küçük resimler
                                                     Wikimedia'dan yüklenir)

Kullanım:
    python scripts/collect_commons.py                          # tam koşu
    python scripts/collect_commons.py --dry-run --max-requests 3

Ön etiket kuralları için bkz. docs/kararlar.md (K-004, K-005, K-006).
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import CANDIDATES_DIR, DatasetConfig, user_agent  # noqa: E402
from src.io_utils import read_csv_rows, write_csv_rows  # noqa: E402
from src.text_utils import fold  # noqa: E402

API_URL = "https://commons.wikimedia.org/w/api.php"

# (kategori, alt kategori derinliği)
CATEGORY_SEEDS = [
    ("Category:Turkish kilims", 1),
    ("Category:Kilims", 0),
    ("Category:Kilim motifs", 0),
]
MOTIF_CATEGORY = "Kilim motifs"
# Anadolu dışı veya kilimle ilgisiz alt kategoriler (K-004)
EXCLUDED_SUBCATS = {
    "Category:Pirot Kilim",
    "Category:Pirot kilim",
    "Category:Kilims of Tunisia",
    "Category:Kilim (Egyptian carpet)",
    "Category:Jajim",
    "Category:Grave of Rudolf Nureyev",
}

SEARCH_TERMS = [
    "Anadolu kilimi", "Konya kilim", "Karapınar kilim", "Denizli kilim", "Mut kilim",
    "Malatya kilim", "Şarkışla kilim", "Hotamış kilim", "Bergama kilim",
    "Turkish kilim", "Anatolian kilim",
]

# "ortam" profili: eğik/gerçek ortam fotoğrafları için dükkân, çarşı, müze iç mekânı (K-012)
ORTAM_CATEGORY_SEEDS = [
    ("Category:Carpet shops in Turkey", 1),
    ("Category:Carpet shops in Istanbul", 0),
    ("Category:Rug and carpet shops", 0),
    ("Category:Carpet shops", 0),
    ("Category:Arasta Bazaar", 0),
    ("Category:Kayseri carpets auction", 0),
    ("Category:Yörük", 0),
]
ORTAM_SEARCH_TERMS = [
    "kilim interior", "museum interior kilim", "kilim floor", "kilim hanging", "kilim shop",
    "carpet shop Göreme", "carpet shop Cappadocia", "Grand Bazaar carpet shop", "Kapalıçarşı halı",
    "kilim seller", "ethnography museum kilim", "traditional house interior kilim",
    "Safranbolu house interior", "nomad tent kilim",
]
PROFILES = {
    "temel": {"seeds": CATEGORY_SEEDS, "terms": SEARCH_TERMS, "suffix": "", "relaxed": False},
    "ortam": {"seeds": ORTAM_CATEGORY_SEEDS, "terms": ORTAM_SEARCH_TERMS, "suffix": "_ortam",
              "relaxed": True},
}

EXTMETA_FIELDS = [
    "ObjectName", "ImageDescription", "Artist", "Credit", "LicenseShortName",
    "LicenseUrl", "UsageTerms", "DateTimeOriginal", "Categories", "Restrictions",
]

COLUMNS = [
    "pageid", "dosya_adi", "sayfa_url", "orijinal_url", "thumb_url",
    "genislik", "yukseklik", "kisa_kenar", "boyut_bayt", "mime",
    "lisans", "lisans_url", "paylasilabilir", "yazar", "aciklama", "nesne_adi", "tarih",
    "kategoriler", "bulundugu_yer", "tr_isareti", "karisik_koken_isareti",
    "on_durum", "on_durum_nedeni", "sorgu_tarihi",
]
STATUS_ORDER = ["aday", "belirsiz", "motif_ornegi", "ele"]

# --- Köken işaretleri (Türkçe karakterler katlanmış, küçük harfle eşleşir) -----------
TR_PATTERNS = [
    r"turk(?!men|oman|estan|istan)\w*", r"turc(?:o|a|hia|hi|he)", r"turqu\w*",
    r"anatol\w*", r"anadolu\w*", r"yoruk\w*", r"yuruk\w*",
    r"konya", r"karapinar", r"denizli", r"mut", r"malatya", r"sarkisla", r"hotamis",
    r"bergama", r"aksaray", r"esme", r"balikesir", r"kayseri", r"sivas", r"obruk",
    r"antalya", r"ankara", r"afyon\w*", r"usak", r"canakkale", r"ayvacik", r"fethiye",
    r"adana", r"nigde", r"erzurum", r"kirsehir", r"yahyali", r"kars", r"aydin", r"milas",
]
MIXED_PATTERNS = [
    r"caucas\w*", r"kafkas\w*", r"kaukas\w*", r"persia\w*", r"iran\w*", r"shirvan", r"sirvan",
    r"kuba", r"quba", r"kazak", r"ganja", r"gendje", r"karaba(?:gh|kh|g)\w*", r"senneh", r"sehna",
    r"qashqa\w*", r"kashkai", r"bakhtiar\w*", r"afshar", r"luri", r"azerbai\w*", r"azerbaycan",
    r"armenia\w*", r"ermeni\w*", r"dagestan", r"verneh", r"shahsavan", r"sahsavan",
    r"moghan", r"mughan", r"tunis\w*", r"pirot", r"serbia\w*", r"egypt\w*", r"morocc\w*",
    # "Türkmen" Anadolu'da yerel dokuyucu grup adı da olduğundan tek başına karışık sayılmaz;
    # yalnızca ülke adı (Turkmenistan) karışık köken işaretidir.
    r"maroc\w*", r"berber", r"afghan\w*", r"uzbek\w*", r"turkmenistan",
    r"baluch\w*", r"syria\w*",
]
KILIM_PATTERNS = [r"kilim\w*", r"kelim\w*", r"flat[- ]?weave\w*", r"duz dokuma", r"cicim", r"zili"]
CARPET_PATTERNS = [r"carpet\w*", r"rugs?", r"tappet\w*", r"teppich\w*", r"tapis", r"hali"]
FREE_LICENSE = re.compile(
    r"^(cc0|cc[ -]by|public domain|pd\b|pd-|gfdl|fal\b|free art|attribution)", re.IGNORECASE)

def _compile(patterns: list[str]) -> re.Pattern:
    return re.compile(r"\b(" + "|".join(patterns) + r")\b")


TR_RE, MIXED_RE = _compile(TR_PATTERNS), _compile(MIXED_PATTERNS)
KILIM_RE, CARPET_RE = _compile(KILIM_PATTERNS), _compile(CARPET_PATTERNS)


class RequestBudgetExceeded(Exception):
    """`--max-requests` sınırına ulaşıldı."""


# --- HTTP ---------------------------------------------------------------------------
class CommonsClient:
    """Nazik API istemcisi: sabit bekleme, maxlag, üstel geri çekilme, istek bütçesi."""

    def __init__(self, cfg: DatasetConfig, delay_s: float, max_requests: int | None):
        self.cfg = cfg
        self.delay_s = delay_s
        self.max_requests = max_requests
        self.request_count = 0
        self._last = 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = f"{user_agent()} python-requests/{requests.__version__}"

    def get(self, params: dict) -> dict:
        params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
        for attempt in range(self.cfg.max_retries):
            if self.max_requests is not None and self.request_count >= self.max_requests:
                raise RequestBudgetExceeded
            wait = self.delay_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.request_count += 1
            try:
                resp = self.session.get(API_URL, params=params, timeout=self.cfg.timeout_s)
            except requests.RequestException as exc:
                self._backoff(attempt, f"bağlantı hatası: {exc}")
                continue
            if resp.status_code == 429 or resp.status_code >= 500:
                self._backoff(attempt, f"HTTP {resp.status_code}", resp.headers.get("Retry-After"))
                continue
            resp.raise_for_status()
            try:
                data = resp.json()
            except ValueError:
                self._backoff(attempt, "boş/geçersiz JSON yanıtı")
                continue
            if "error" in data:
                code = data["error"].get("code", "")
                if code in ("maxlag", "ratelimited", "cirrussearch-too-busy-error"):
                    self._backoff(attempt, f"API: {code}", resp.headers.get("Retry-After"))
                    continue
                raise RuntimeError(f"API hatası: {data['error']}")
            return data
        raise RuntimeError(f"{self.cfg.max_retries} denemede yanıt alınamadı: {params}")

    def _backoff(self, attempt: int, reason: str, retry_after: str | None = None) -> None:
        delay = 5 * 2 ** attempt
        if retry_after and retry_after.isdigit():
            delay = max(delay, int(retry_after))
        print(f"  ! {reason}; {delay} sn bekleniyor (deneme {attempt + 1})", file=sys.stderr)
        time.sleep(delay)

    def query_all(self, params: dict):
        """`continue` belirteçlerini izleyerek tüm sayfaları sırayla döndürür."""
        cont: dict = {}
        while True:
            data = self.get({**params, **cont})
            yield data
            if "continue" not in data:
                return
            cont = data["continue"]


# --- Toplama ------------------------------------------------------------------------
def short_cat(title: str) -> str:
    return title.removeprefix("Category:")


def add_found(found: dict, pageid: int, title: str, source: str) -> None:
    entry = found.setdefault(pageid, {"pageid": pageid, "title": title, "sources": []})
    if source not in entry["sources"]:
        entry["sources"].append(source)


def walk_category(client: CommonsClient, title: str, depth: int, found: dict,
                  visited: set, path: str = "") -> None:
    """Kategorideki dosyaları toplar; `depth > 0` ise hariç olmayan alt kategorilere iner."""
    if title in visited:
        return
    visited.add(title)
    label = f"{path}/{short_cat(title)}" if path else short_cat(title)
    print(f"- kategori: {label}")
    subcats = []
    params = {"action": "query", "list": "categorymembers", "cmtitle": title,
              "cmtype": "file|subcat", "cmlimit": "500"}
    for data in client.query_all(params):
        for m in data["query"]["categorymembers"]:
            if m["ns"] == 6:
                add_found(found, m["pageid"], m["title"], f"kat:{label}")
            elif m["ns"] == 14:
                subcats.append(m["title"])
    if depth <= 0:
        return
    for sub in subcats:
        if sub in EXCLUDED_SUBCATS:
            print(f"  (hariç) {short_cat(sub)}")
            continue
        walk_category(client, sub, depth - 1, found, visited, label)


def search_files(client: CommonsClient, term: str, limit: int, found: dict) -> int:
    """Dosya ad alanında tam metin arama (yalnızca raster görseller)."""
    data = client.get({"action": "query", "list": "search", "srsearch": f"{term} filetype:bitmap",
                       "srnamespace": "6", "srlimit": str(limit), "srprop": ""})
    hits = data["query"]["search"]
    for h in hits:
        add_found(found, h["pageid"], h["title"], f"ara:{term}")
    print(f"- arama: {term!r} → {len(hits)} sonuç")
    return len(hits)


def fetch_imageinfo(client: CommonsClient, pageids: list[int]) -> dict[int, dict]:
    """50'lik paketlerle imageinfo + extmetadata çeker. pageid → sayfa sözlüğü."""
    pages: dict[int, dict] = {}
    for i in range(0, len(pageids), 50):
        batch = pageids[i:i + 50]
        params = {"action": "query", "pageids": "|".join(map(str, batch)), "prop": "imageinfo",
                  "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "320",
                  "iiextmetadatafilter": "|".join(EXTMETA_FIELDS), "iiextmetadatalanguage": "en"}
        for data in client.query_all(params):
            for page in data["query"]["pages"]:
                existing = pages.setdefault(page["pageid"], page)
                if existing is not page and "imageinfo" in page:
                    existing["imageinfo"] = page["imageinfo"]
        print(f"- imageinfo: {min(i + 50, len(pageids))}/{len(pageids)}")
    return pages


# --- Satır oluşturma ve ön etiketleme -------------------------------------------------
def clean_html(value) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def matches(regex: re.Pattern, text: str) -> list[str]:
    return sorted({m.group(1) for m in regex.finditer(text)})


def classify(row: dict, sources: list[str], relaxed: bool = False) -> tuple[str, str]:
    """(on_durum, neden). Kurallar: docs/kararlar.md K-005.

    `relaxed` ("ortam" profili): yalnızca aramadan gelen dosyada "kilim" ya da "halı/carpet"
    kelimesinin açıklamada geçmesi de yeterlidir. Dükkân/iç mekân fotoğraflarının başlığında
    çoğunlukla "kilim" geçmez (K-012).
    """
    notes = []
    head = fold(" ".join([row["dosya_adi"], row["nesne_adi"], row["kategoriler"]]))
    if CARPET_RE.search(head) and not KILIM_RE.search(fold(row["dosya_adi"] + " " + row["nesne_adi"])):
        notes.append("başlıkta halı/carpet geçiyor, düğümlü halı olabilir")

    if row["karisik_koken_isareti"]:
        notes.insert(0, f"karışık köken işareti: {row['karisik_koken_isareti']}")
    if all(s == f"kat:{MOTIF_CATEGORY}" for s in sources):
        return "motif_ornegi", "; ".join(["yalnızca 'Kilim motifs' kategorisinde (şablon adayı)"] + notes)
    if not row["mime"].startswith("image/") or row["mime"] in ("image/svg+xml",):
        return "ele", f"raster değil ({row['mime'] or 'bilgi yok'})"
    if row["kisa_kenar"] < DatasetConfig().min_short_edge:
        return "ele", f"kısa kenar {row['kisa_kenar']} px < {DatasetConfig().min_short_edge}"
    if relaxed:
        full = head + " " + fold(row["aciklama"])
        if all(s.startswith("ara:") for s in sources) and not (KILIM_RE.search(full)
                                                                or CARPET_RE.search(full)):
            return "ele", "yalnızca aramadan geldi; kilim/halı geçmiyor"
    elif all(s.startswith("ara:") for s in sources) and not KILIM_RE.search(head):
        return "ele", "yalnızca aramadan geldi; başlık/kategoride kilim geçmiyor"
    if row["karisik_koken_isareti"]:
        return "belirsiz", "; ".join(notes)
    if not row["tr_isareti"]:
        return "belirsiz", "; ".join(["Türk/Anadolu işareti yok"] + notes)
    return "aday", "; ".join(notes)


def build_row(page: dict, sources: list[str], today: str, relaxed: bool = False) -> dict:
    info = (page.get("imageinfo") or [{}])[0]
    meta = info.get("extmetadata", {})

    def m(key: str) -> str:
        return clean_html(meta.get(key, {}).get("value", ""))

    width, height = int(info.get("width") or 0), int(info.get("height") or 0)
    license_name = m("LicenseShortName")
    row = {
        "pageid": page["pageid"],
        "dosya_adi": page["title"].removeprefix("File:"),
        "sayfa_url": info.get("descriptionurl", ""),
        "orijinal_url": info.get("url", ""),
        "thumb_url": info.get("thumburl", ""),
        "genislik": width,
        "yukseklik": height,
        "kisa_kenar": min(width, height),
        "boyut_bayt": int(info.get("size") or 0),
        "mime": info.get("mime", ""),
        "lisans": license_name or "belirsiz",
        "lisans_url": m("LicenseUrl"),
        "paylasilabilir": "evet" if FREE_LICENSE.search(license_name) else "belirsiz",
        "yazar": m("Artist")[:200],
        "aciklama": m("ImageDescription")[:1000],
        "nesne_adi": m("ObjectName"),
        "tarih": m("DateTimeOriginal")[:100],
        "kategoriler": m("Categories").replace("|", "; "),
        "bulundugu_yer": " | ".join(sources),
        "sorgu_tarihi": today,
    }
    # Kategori yolu (ör. "Turkish kilims/…") kanıttır; arama terimi kanıt değildir, katılmaz.
    category_paths = [s for s in sources if s.startswith("kat:")]
    signal_text = fold(" ".join([row["dosya_adi"], row["nesne_adi"], row["aciklama"],
                                 row["kategoriler"], *category_paths]))
    row["tr_isareti"] = ";".join(matches(TR_RE, signal_text))
    row["karisik_koken_isareti"] = ";".join(matches(MIXED_RE, signal_text))
    if "imageinfo" not in page:
        row["on_durum"], row["on_durum_nedeni"] = "ele", "imageinfo yok (silinmiş/eksik dosya)"
    else:
        row["on_durum"], row["on_durum_nedeni"] = classify(row, sources, relaxed)
    return row


# --- Çıktılar -----------------------------------------------------------------------
def write_preview(path: Path, rows: list[dict], heading: str = "Commons kilim adayları") -> None:
    """Elle seçim için küçük resim ızgarası (görseller tarayıcıda kaynak sunucudan yüklenir).

    `rows` Commons sütun adlarını kullanır; Met gibi diğer kaynaklar satırlarını bu adlara eşler.
    """
    counts = Counter(r["on_durum"] for r in rows)
    buttons = "".join(
        f'<button data-f="{s}">{s} ({counts.get(s, 0)})</button>' for s in STATUS_ORDER)
    cards = []
    for r in rows:
        e = {k: html.escape(str(v)) for k, v in r.items()}
        flags = []
        if r["tr_isareti"]:
            flags.append(f'<span class="tr">TR: {e["tr_isareti"]}</span>')
        if r["karisik_koken_isareti"]:
            flags.append(f'<span class="mix">karışık: {e["karisik_koken_isareti"]}</span>')
        cards.append(
            f'<figure class="card" data-s="{e["on_durum"]}">'
            f'<a href="{e["sayfa_url"]}" target="_blank" rel="noopener">'
            f'<img loading="lazy" referrerpolicy="no-referrer" src="{e["thumb_url"]}" alt=""></a>'
            f'<figcaption><b class="st {e["on_durum"]}">{e["on_durum"]}</b> '
            f'<span class="id">#{e["pageid"]}</span><br>'
            f'<a href="{e["sayfa_url"]}" target="_blank" rel="noopener">{e["dosya_adi"]}</a><br>'
            f'{e["genislik"]}×{e["yukseklik"]} · {e["lisans"]}<br>{" ".join(flags)}'
            f'<small>{e["on_durum_nedeni"]}</small></figcaption></figure>')
    page = f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(heading)}</title>
<style>
:root {{ --bg:#faf8f5; --fg:#1f1d1a; --muted:#6b665e; --card:#fff; --line:#e4dfd7;
        --aday:#2f7d4f; --belirsiz:#b7791f; --motif:#5a5fb0; --ele:#9b3b3b; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#191816; --fg:#ece8e1; --muted:#a39d93; --card:#232120; --line:#36332f; }} }}
body {{ margin:0; padding:16px; font:14px/1.4 system-ui, sans-serif; background:var(--bg); color:var(--fg); }}
h1 {{ font-size:20px; margin:0 0 4px; }} p {{ color:var(--muted); margin:0 0 12px; }}
nav {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:16px; }}
button {{ font:inherit; padding:4px 10px; border:1px solid var(--line); border-radius:6px;
         background:var(--card); color:var(--fg); cursor:pointer; }}
button.on {{ outline:2px solid var(--fg); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:12px; }}
.card {{ margin:0; background:var(--card); border:1px solid var(--line); border-radius:8px; overflow:hidden; }}
.card img {{ width:100%; height:200px; object-fit:contain; background:#0001; display:block; }}
figcaption {{ padding:8px; word-break:break-word; }} figcaption a {{ color:inherit; }}
small {{ display:block; color:var(--muted); margin-top:4px; }}
.st {{ color:#fff; padding:1px 6px; border-radius:4px; font-size:12px; }}
.st.aday {{ background:var(--aday); }} .st.belirsiz {{ background:var(--belirsiz); }}
.st.motif_ornegi {{ background:var(--motif); }} .st.ele {{ background:var(--ele); }}
.id {{ color:var(--muted); font-size:12px; }}
.tr {{ color:var(--aday); font-size:12px; }} .mix {{ color:var(--ele); font-size:12px; margin-left:4px; }}
</style></head><body>
<h1>{html.escape(heading)}</h1>
<p>{len(rows)} dosya · ön durumlar otomatik, nihai seçim elle · kartlar kaynak sayfasına bağlı</p>
<nav><button data-f="hepsi" class="on">hepsi ({len(rows)})</button>{buttons}</nav>
<div class="grid">{''.join(cards)}</div>
<script>
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {{
  document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.card').forEach(c =>
    c.style.display = (b.dataset.f === 'hepsi' || c.dataset.s === b.dataset.f) ? '' : 'none');
}});
</script></body></html>"""
    path.write_text(page, encoding="utf-8")


def print_summary(rows: list[dict], request_count: int) -> None:
    status = Counter(r["on_durum"] for r in rows)
    sources = Counter(s.split(":")[0] + ":" + s.split(":", 1)[1].split("/")[0]
                      for r in rows for s in r["bulundugu_yer"].split(" | "))
    raster = [r for r in rows if r["mime"].startswith("image/") and r["mime"] != "image/svg+xml"]
    big = sum(r["kisa_kenar"] >= DatasetConfig().min_short_edge for r in raster)
    aday = [r for r in rows if r["on_durum"] == "aday"]

    print("\n=== ÖZET ===")
    print(f"API isteği: {request_count} · tekil dosya: {len(rows)}")
    print("Ön durum: " + ", ".join(f"{s}={status.get(s, 0)}" for s in STATUS_ORDER))
    print(f"Kısa kenar ≥{DatasetConfig().min_short_edge} px: {big}/{len(raster)} raster dosya")
    print("Kaynak (bir dosya birden çok kaynaktan gelebilir):")
    for s, n in sources.most_common():
        print(f"  {n:4d}  {s}")
    print("Lisans (tümü):")
    for s, n in Counter(r["lisans"] for r in rows).most_common(8):
        print(f"  {n:4d}  {s}")
    print("\n=== İNDİRME ÖNERİSİ (Adım 3, onay bekliyor; indirme yapılmadı) ===")
    print(f"on_durum=aday: {len(aday)} dosya, toplam ~{sum(r['boyut_bayt'] for r in aday) / 1e6:.0f} MB")
    print("Lisans: " + ", ".join(f"{s}={n}" for s, n in Counter(r["lisans"] for r in aday).most_common()))
    print("Paylaşılabilir: " + ", ".join(
        f"{s}={n}" for s, n in Counter(r["paylasilabilir"] for r in aday).most_common()))


# --- Ana akış -----------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dry-run", action="store_true",
                   help="İlk kategori + ilk terim + 10 dosyalık imageinfo; dosya yazmaz")
    p.add_argument("--max-requests", type=int, default=None, help="Toplam API isteği üst sınırı")
    p.add_argument("--search-limit", type=int, default=50, help="Terim başına arama sonucu (≤50)")
    p.add_argument("--delay", type=float, default=DatasetConfig().request_delay_s,
                   help="İstekler arası bekleme (sn)")
    p.add_argument("--out-dir", type=Path, default=CANDIDATES_DIR)
    p.add_argument("--profile", choices=list(PROFILES), default="temel",
                   help="temel: kilim kategorileri; ortam: dükkân/çarşı/iç mekân (eğik fotoğraflar)")
    args = p.parse_args(argv)

    cfg = DatasetConfig()
    prof = PROFILES[args.profile]
    client = CommonsClient(cfg, args.delay, args.max_requests)
    print(f"User-Agent: {client.session.headers['User-Agent']} · profil: {args.profile}")
    seeds = [(prof["seeds"][0][0], 0)] if args.dry_run else prof["seeds"]
    terms = prof["terms"][:1] if args.dry_run else prof["terms"]
    # Diğer profillerde zaten listelenmiş dosyaları tekrar etme
    known: set[int] = set()
    for other in PROFILES.values():
        other_csv = args.out_dir / f"candidates_commons{other['suffix']}.csv"
        if other is not prof and other_csv.exists():
            known |= {int(r["pageid"]) for r in read_csv_rows(other_csv)}
    found: dict[int, dict] = {}
    pages: dict[int, dict] = {}
    try:
        visited: set = set()
        for title, depth in seeds:
            walk_category(client, title, depth, found, visited)
        for term in terms:
            search_files(client, term, min(args.search_limit, 50), found)
        skipped = [pid for pid in found if pid in known]
        for pid in skipped:
            del found[pid]
        if skipped:
            print(f"- önceki taramada zaten olan {len(skipped)} dosya atlandı")
        ids = list(found)[:10] if args.dry_run else list(found)
        pages = fetch_imageinfo(client, ids)
    except RequestBudgetExceeded:
        print(f"! --max-requests={args.max_requests} sınırına ulaşıldı; eldeki sonuçlarla devam.",
              file=sys.stderr)

    today = date.today().isoformat()
    rows = [build_row(pages[pid], found[pid]["sources"], today, prof["relaxed"])
            for pid in found if pid in pages]
    rows.sort(key=lambda r: (STATUS_ORDER.index(r["on_durum"]), -r["kisa_kenar"]))

    if args.dry_run:
        for r in rows:
            print(f"  [{r['on_durum']}] {r['dosya_adi']} {r['genislik']}x{r['yukseklik']} "
                  f"{r['lisans']} TR={r['tr_isareti']!r} KARIŞIK={r['karisik_koken_isareti']!r} "
                  f"← {r['bulundugu_yer']} | {r['on_durum_nedeni']}")
        print(f"(dry-run) {len(found)} dosya bulundu, {len(rows)} için imageinfo, "
              f"{client.request_count} istek. Dosya yazılmadı.")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.out_dir / f"candidates_commons{prof['suffix']}.csv"
    html_path = args.out_dir / f"onizleme_commons{prof['suffix']}.html"
    write_csv_rows(csv_path, rows, COLUMNS)
    write_preview(html_path, rows)
    print_summary(rows, client.request_count)
    print(f"\nYazıldı: {csv_path.relative_to(ROOT)}\nYazıldı: {html_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
