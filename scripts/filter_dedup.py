#!/usr/bin/env python3
"""İndirilen Commons görsellerini otomatik eler ve elle seçim sayfası üretir.

Otomatik adımlar:
1. Çözünürlük: kısa kenar < 800 px → `ele_kucuk`.
2. Kopya: pHash Hamming mesafesi ≤ eşik (varsayılan 6) olanlar aynı kopya grubuna girer.
   Grubun en yüksek çözünürlüklü üyesi kalır, diğerleri `ele_kopya` olur.
3. Olası benzer: pHash mesafesi eşik ile 12 arasında olanlar elle kontrol için not edilir.
4. Seri adı, yöre önerisi ve güvenilirlik önerisi kaynak metninden çıkarılır.

Çıktılar (görsellere dokunmaz, raw/ salt okunur):
    candidates/eleme_commons.csv
    candidates/secim_commons.html   tarayıcıda işaretle → "CSV indir"
    candidates/thumbs/*.jpg         küçük resimler (git dışı)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

import imagehash
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import CANDIDATES_DIR, RAW_DIR, DatasetConfig  # noqa: E402
from src.io_utils import read_commons_candidates, read_csv_rows, write_csv_rows  # noqa: E402
from src.text_utils import fold, suggest_region  # noqa: E402

Image.MAX_IMAGE_PIXELS = 300_000_000  # Commons'taki büyük müze fotoğrafları için

COLUMNS = [
    "pageid", "dosya", "dosya_adi", "sayfa_url", "lisans", "varyant", "genislik", "yukseklik",
    "kisa_kenar", "phash", "dhash", "kopya_grubu", "olasi_benzer", "seri", "bolge_onerisi",
    "bolge_gerekcesi", "guvenilirlik_onerisi", "notlar", "otomatik_karar", "neden",
]
SIMILAR_MAX = 12
MUSEUM_RE = re.compile(r"\b(museum|museo|muzesi|muze|exposition|exhibition|sergi\w*|"
                       r"collection|koleksiyon\w*|vakif eserleri)\b")


def series_key(title: str) -> str:
    """Aynı çekim serisini bulmak için dosya adından sayıları ve uzantıyı atar."""
    stem = re.sub(r"\.(jpe?g|png|tiff?|webp)$", "", title, flags=re.I)
    stem = re.sub(r"\(\d+\)", "", stem)
    stem = re.sub(r"\d+", "#", stem)
    return re.sub(r"[\s#_,.\-]+$", "", stem).strip()


class UnionFind:
    def __init__(self, items):
        self.parent = {i: i for i in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def analyze_image(path: Path, thumb_path: Path, thumb_size: int) -> dict:
    """Boyut, pHash, dHash hesaplar ve küçük resim yazar."""
    with Image.open(path) as img:
        width, height = img.size
        if img.getexif().get(0x0112, 1) in (5, 6, 7, 8):  # EXIF 90°/270° döndürme
            width, height = height, width
        img.draft("RGB", (thumb_size * 2, thumb_size * 2))  # JPEG'de hızlı küçültülmüş çözme
        img = ImageOps.exif_transpose(img).convert("RGB")
        phash, dhash = imagehash.phash(img), imagehash.dhash(img)
        thumb = img.copy()
        thumb.thumbnail((thumb_size, thumb_size))
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        thumb.save(thumb_path, "JPEG", quality=85)
    return {"w": width, "h": height, "phash": phash, "dhash": dhash}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Commons indirmelerini eler, seçim sayfası üretir.")
    p.add_argument("--threshold", type=int, default=DatasetConfig().hash_hamming_threshold,
                   help="pHash kopya eşiği (Hamming)")
    p.add_argument("--thumb-size", type=int, default=480)
    args = p.parse_args(argv)
    cfg = DatasetConfig()

    cand = read_commons_candidates()  # temel + ortam aday listeleri
    log = {r["pageid"]: r for r in read_csv_rows(CANDIDATES_DIR / "downloads_commons.csv")
           if r["sonuc"] == "indirildi"}
    thumbs_dir = CANDIDATES_DIR / "thumbs"

    rows, hashes = [], {}
    for pid, entry in log.items():
        path = RAW_DIR / entry["dosya"]
        c = cand[pid]
        row = {"pageid": pid, "dosya": entry["dosya"], "dosya_adi": c["dosya_adi"],
               "sayfa_url": c["sayfa_url"], "lisans": c["lisans"], "varyant": entry["varyant"]}
        try:
            info = analyze_image(path, thumbs_dir / f"{path.stem}.jpg", args.thumb_size)
        except Exception as exc:  # bozuk dosya tüm koşuyu durdurmasın
            row.update(otomatik_karar="ele_okunamadi", neden=str(exc))
            rows.append(row)
            continue
        hashes[pid] = info
        text = " ".join([c["dosya_adi"], c["nesne_adi"], c["aciklama"]])
        region, reason = suggest_region(text)
        if not region:
            if "unidentified" in fold(text):
                region, reason = "Anadolu-genel", "kaynakta 'Unidentified'"
            elif c["tr_isareti"]:
                region, reason = "Anadolu-genel", "Türk/Anadolu işareti var, yöre yok"
        notes = [c["on_durum_nedeni"]] if c["on_durum_nedeni"] else []
        if "unidentified" in fold(text):
            notes.append("kaynakta köken 'Unidentified'")
        museum_text = fold(" ".join([text, c["kategoriler"], c["bulundugu_yer"]]))
        row.update({
            "genislik": info["w"], "yukseklik": info["h"], "kisa_kenar": min(info["w"], info["h"]),
            "phash": str(info["phash"]), "dhash": str(info["dhash"]),
            "seri": series_key(c["dosya_adi"]), "bolge_onerisi": region, "bolge_gerekcesi": reason,
            "guvenilirlik_onerisi": "yuksek" if MUSEUM_RE.search(museum_text) else "dusuk",
            "notlar": "; ".join(notes),
        })
        rows.append(row)

    # Kopya grupları (pHash) ve olası benzerler
    ids = list(hashes)
    uf = UnionFind(ids)
    similar: dict[str, list[str]] = {pid: [] for pid in ids}
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            d = hashes[a]["phash"] - hashes[b]["phash"]
            if d <= args.threshold:
                uf.union(a, b)
            elif d <= SIMILAR_MAX:
                similar[a].append(f"{b}({d})")
                similar[b].append(f"{a}({d})")
    groups: dict[str, list[str]] = {}
    for pid in ids:
        groups.setdefault(uf.find(pid), []).append(pid)
    rep_of = {}
    for members in groups.values():
        best = max(members, key=lambda m: hashes[m]["w"] * hashes[m]["h"])
        for m in members:
            rep_of[m] = (best, len(members))

    for row in rows:
        pid = row["pageid"]
        if pid not in hashes:
            continue
        best, size = rep_of[pid]
        row["kopya_grubu"] = best if size > 1 else ""
        row["olasi_benzer"] = " ".join(similar[pid])
        if row["kisa_kenar"] < cfg.min_short_edge:
            row["otomatik_karar"], row["neden"] = "ele_kucuk", f"kısa kenar {row['kisa_kenar']} px"
        elif size > 1 and pid != best:
            row["otomatik_karar"], row["neden"] = "ele_kopya", f"kopyası #{best} (daha büyük)"
        else:
            row["otomatik_karar"], row["neden"] = "gec", ""

    rows.sort(key=lambda r: (r.get("seri", ""), r["pageid"]))
    write_csv_rows(CANDIDATES_DIR / "eleme_commons.csv", rows, COLUMNS)
    write_selection_page(CANDIDATES_DIR / "secim_commons.html", rows)

    from collections import Counter
    dec = Counter(r["otomatik_karar"] for r in rows)
    dup_groups = sum(1 for m in groups.values() if len(m) > 1)
    print(f"İncelenen: {len(rows)} · " + ", ".join(f"{k}={v}" for k, v in dec.most_common()))
    print(f"Kopya grubu: {dup_groups} · olası benzer çifti olan görsel: "
          f"{sum(1 for v in similar.values() if v)}")
    print(f"Seri sayısı: {len({r.get('seri') for r in rows})}")
    print("Bölge önerisi: " + ", ".join(
        f"{k or '—'}={v}" for k, v in Counter(r.get("bolge_onerisi", "") for r in rows).most_common(12)))
    print("Yazıldı: candidates/eleme_commons.csv, candidates/secim_commons.html")
    return 0


def write_selection_page(path: Path, rows: list[dict]) -> None:
    """Elle seçim sayfası: frontal/oblique/ele işaretleme, yöre ve aynı-kilim kodu, CSV dışa aktarım.

    `candidates/oneriler_claude.csv` varsa her görsel için öneri gösterilir ve henüz karar
    verilmemiş görsellerde ön işaret olarak kullanılır. Kullanıcının kararı her zaman önceliklidir.
    """
    sug_path = path.parent / "oneriler_claude.csv"
    sugs = {r["pageid"]: r for r in read_csv_rows(sug_path)} if sug_path.exists() else {}
    items = []
    for r in rows:
        sug = sugs.get(r["pageid"], {})
        guess = r.get("bolge_onerisi", "")
        items.append({
            "id": r["pageid"], "file": r["dosya"], "title": r["dosya_adi"], "url": r["sayfa_url"],
            "lic": r["lisans"], "w": r.get("genislik", ""), "h": r.get("yukseklik", ""),
            "auto": r["otomatik_karar"], "why": r.get("neden", ""), "notes": r.get("notlar", ""),
            "series": r.get("seri", ""), "similar": r.get("olasi_benzer", ""),
            "region": "" if guess.endswith("?") else guess,
            "regionHint": guess if guess.endswith("?") else "",
            "thumb": f"thumbs/{Path(r['dosya']).stem}.jpg", "raw": f"../raw/{r['dosya']}",
            "no": sug.get("no", ""), "sug": sug.get("oneri", ""), "conf": sug.get("guven", ""),
            "sugWhy": sug.get("neden", ""), "sugKilim": sug.get("kilim_no", ""),
        })
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    page = SELECTION_TEMPLATE.replace("__DATA__", data)
    path.write_text(page, encoding="utf-8")


SELECTION_TEMPLATE = r"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kilim Seçimi</title>
<style>
:root { --bg:#faf8f5; --fg:#1f1d1a; --muted:#6b665e; --card:#fff; --line:#e4dfd7; --accent:#2b5d8a;
        --fr:#2f7d4f; --ob:#5a5fb0; --mu:#b7791f; --ki:#2b7a8a; --el:#9b3b3b; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#191816; --fg:#ece8e1; --muted:#a39d93; --card:#232120; --line:#36332f; --accent:#7fb0dc; } }
* { box-sizing:border-box; }
body { margin:0; font:14px/1.45 system-ui, sans-serif; background:var(--bg); color:var(--fg); }
header { position:sticky; top:0; z-index:2; background:var(--bg); border-bottom:1px solid var(--line);
         padding:10px 16px; display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
header h1 { font-size:17px; margin:0 12px 0 0; }
.count { font-variant-numeric:tabular-nums; }
button, select { font:inherit; padding:4px 10px; border:1px solid var(--line); border-radius:6px;
                 background:var(--card); color:var(--fg); cursor:pointer; }
button.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
details { margin:12px 16px; color:var(--muted); } details b { color:var(--fg); }
main { padding:0 16px 40px; }
h2 { font-size:14px; margin:20px 0 8px; color:var(--muted); font-weight:600; }
.grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(260px, 1fr)); gap:12px; }
.card { background:var(--card); border:2px solid var(--line); border-radius:8px; overflow:hidden; }
.card.active { border-color:var(--accent); }
.card.k-frontal { border-color:var(--fr); } .card.k-oblique { border-color:var(--ob); }
.card.k-coklu { border-color:var(--mu); } .card.k-kismi { border-color:var(--ki); }
.card.k-ele { opacity:.5; }
.card img { width:100%; height:220px; object-fit:contain; background:#0001; display:block; cursor:zoom-in; }
.body { padding:8px; display:flex; flex-direction:column; gap:6px; }
.title { word-break:break-word; } .title a { color:inherit; }
.meta, .hint { color:var(--muted); font-size:12px; }
.auto { font-size:12px; padding:1px 6px; border-radius:4px; background:var(--el); color:#fff; }
.sug { font-size:12px; color:var(--muted); } .sug b { color:var(--fg); }
.sug.diff { color:#b7791f; } .sug .ok { color:var(--fr); font-weight:700; }
.seg { display:flex; } .seg label { flex:1; text-align:center; padding:4px 0; border:1px solid var(--line);
  cursor:pointer; font-size:13px; } .seg label:first-child { border-radius:6px 0 0 6px; }
.seg label:last-child { border-radius:0 6px 6px 0; } .seg input { display:none; }
.seg input:checked + span { font-weight:700; }
.seg label:has(input[value=frontal]:checked) { background:var(--fr); color:#fff; }
.seg label:has(input[value=oblique]:checked) { background:var(--ob); color:#fff; }
.seg label:has(input[value=coklu]:checked) { background:var(--mu); color:#fff; }
.seg label:has(input[value=kismi]:checked) { background:var(--ki); color:#fff; }
.seg label:has(input[value=ele]:checked) { background:var(--el); color:#fff; }
.row { display:flex; gap:6px; } .row input { flex:1; min-width:0; font:inherit; padding:3px 6px;
  border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--fg); }
</style></head><body>
<header>
  <h1>Kilim seçimi</h1>
  <span class="count" id="counts"></span>
  <select id="filter">
    <option value="all">Hepsi</option><option value="none">İşaretsiz</option>
    <option value="frontal">Frontal</option><option value="oblique">Oblique</option>
    <option value="coklu">Çoklu</option><option value="kismi">Kısmi</option>
    <option value="ele">Ele</option><option value="auto">Otomatik elenenler</option>
    <option value="unchecked">Kontrol edilmemiş öneriler</option>
    <option value="lowconf">Önerisi orta/düşük güvenli</option>
    <option value="diff">Öneriden farklı karar</option>
  </select>
  <button class="primary" id="export">CSV indir</button>
</header>
<details open><summary>Nasıl kullanılır</summary>
<p><b>Ölçüt:</b> Kilimin dört köşesi görünüyor, filigran ve yazı yok, düğümlü halı değil, Türk/Anadolu
kilimi. <b>Frontal</b>: karşıdan, düz çekilmiş. <b>Oblique</b>: eğik, asılı ya da gerçek ortamda.
Uymayanları <b>ele</b> olarak işaretle. Fotoğrafta <b>birden fazla kilim</b> varsa ve en az biri
kullanılabilir durumdaysa <b>çoklu</b> işaretle. Bu kilimler sonra tek tek kırpılacak.
Kilim düz duruyor ama sadece bir bölümü çekilmişse (köşeler ya da kenarlar kadraj dışında, ortadan
yakın çekim) <b>kısmi</b> işaretle. Bunlar uygulamanın kısmi fotoğraf modunu test edecek.</p>
<p><b>Aynı kilim</b> kutusu: Aynı kilimin birden çok fotoğrafı varsa hepsine aynı kodu yaz (ör. K1).
Değerlendirmede bunlar tek kilim sayılır. <b>Yöre</b> kaynak metninden önerildi. "?" ipuçları büyük
olasılıkla müzenin bulunduğu şehirdir. Emin değilsen <i>Anadolu-genel</i> ya da <i>belirsiz</i> yaz.</p>
<p><b>Öneriler:</b> Claude 198 görsele baktı ve ön işaret koydu. Her kartta öneri, güven ve gerekçe yazar.
Öneriye katılıyorsan <b>Enter</b> ile onayla, katılmıyorsan tuşla değiştir. Önce
<i>Önerisi orta/düşük güvenli</i> filtresine bakmanı öneririm. Onaylanan kartlarda ✓ görünür.</p>
<p><b>Klavye:</b> kart seçiliyken <b>f</b> frontal · <b>o</b> oblique · <b>m</b> çoklu · <b>p</b> kısmi · <b>e</b> ele · <b>j/k</b> sonraki/önceki ·
görsele tıkla = tam boy. Seçimler bu tarayıcıda kendiliğinden saklanır. Bitince <b>CSV indir</b>
ile <code>secim_commons.csv</code> dosyasını al.</p>
</details>
<main id="main"></main>
<script>
const ITEMS = __DATA__;
const KEY = "secim_commons_v2", OLD_KEY = "secim_commons_v1";
let state = {}, old = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
try { old = JSON.parse(localStorage.getItem(OLD_KEY) || "{}"); } catch (e) { old = {}; }
for (const it of ITEMS) {
  if (state[it.id]) continue;
  // Önceki sürümde kullanıcının kendi verdiği karar (otomatik "ele" ön değeri hariç) korunur.
  const o = old[it.id] || {};
  const userSet = !!o.karar && !(it.auto.startsWith("ele") && o.karar === "ele");
  state[it.id] = {
    karar: userSet ? o.karar : (it.sug || (it.auto.startsWith("ele") ? "ele" : "")),
    bolge: o.bolge !== undefined ? o.bolge : it.region,
    kilim_no: o.kilim_no || it.sugKilim || "",
    not: o.not || "",
    src: userSet ? "user" : (it.sug ? "claude" : ""),
  };
}
// Öneri güncellendiyse kullanıcının henüz dokunmadığı kartlar yeni öneriyi alır.
for (const it of ITEMS) {
  const s = state[it.id];
  if (s.src === "claude" && it.sug && s.karar !== it.sug) s.karar = it.sug;
}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const main = document.getElementById("main");
let html = "", lastSeries = null;
for (const it of ITEMS) {
  if (it.series !== lastSeries) {
    if (lastSeries !== null) html += "</div>";
    html += `<h2>${esc(it.series || "—")}</h2><div class="grid">`;
    lastSeries = it.series;
  }
  const auto = it.auto !== "gec" ? `<span class="auto">${esc(it.auto)}</span> ${esc(it.why)}` : "";
  html += `<article class="card" data-id="${esc(it.id)}" tabindex="0">
    <a href="${esc(it.raw)}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(it.thumb)}" alt=""></a>
    <div class="body">
      <div class="title"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></div>
      <div class="meta">${it.no ? `<b>No ${esc(it.no)}</b> · ` : ""}#${esc(it.id)} · ${esc(it.w)}×${esc(it.h)} · ${esc(it.lic)}</div>
      ${auto ? `<div class="meta">${auto}</div>` : ""}
      ${it.notes ? `<div class="hint">${esc(it.notes)}</div>` : ""}
      ${it.similar ? `<div class="hint">benzer olabilir: ${esc(it.similar)}</div>` : ""}
      ${it.sug ? `<div class="sug">Öneri: <b>${esc(it.sug)}</b> · güven ${esc(it.conf)} — ${esc(it.sugWhy)} <span class="ok"></span></div>` : ""}
      <div class="seg">${[["frontal","frontal"],["oblique","oblique"],["coklu","çoklu"],["kismi","kısmi"],["ele","ele"]].map(([v, t]) =>
        `<label><input type="radio" name="k${esc(it.id)}" value="${v}"><span>${t}</span></label>`).join("")}</div>
      <div class="row"><input data-f="bolge" placeholder="${esc(it.regionHint || "yöre")}" title="Yöre">
        <input data-f="kilim_no" placeholder="aynı kilim (K1)" title="Aynı kilim kodu"></div>
      <div class="row"><input data-f="not" placeholder="not"></div>
    </div></article>`;
}
main.innerHTML = html + "</div>";
const cards = [...document.querySelectorAll(".card")];
function paint(card) {
  const s = state[card.dataset.id];
  card.classList.remove("k-frontal", "k-oblique", "k-coklu", "k-kismi", "k-ele");
  if (s.karar) card.classList.add("k-" + s.karar);
  card.querySelectorAll("input[type=radio]").forEach(r => r.checked = r.value === s.karar);
  card.querySelectorAll("input[data-f]").forEach(i => { if (document.activeElement !== i) i.value = s[i.dataset.f]; });
  const it = ITEMS.find(x => x.id === card.dataset.id), sug = card.querySelector(".sug");
  if (sug) {
    sug.classList.toggle("diff", s.karar !== it.sug);
    sug.querySelector(".ok").textContent = s.src === "user" ? (s.karar === it.sug ? "✓ onaylandı" : "✓ değiştirildi") : "";
  }
}
function counts() {
  const c = {frontal:0, oblique:0, coklu:0, kismi:0, ele:0, "":0};
  for (const it of ITEMS) c[state[it.id].karar]++;
  const unchecked = ITEMS.filter(it => state[it.id].src === "claude").length;
  document.getElementById("counts").textContent =
    `frontal ${c.frontal} · oblique ${c.oblique} · çoklu ${c.coklu} · kısmi ${c.kismi} · ele ${c.ele} · işaretsiz ${c[""]} · kontrol edilmemiş ${unchecked}`;
}
function setKarar(card, v) {
  Object.assign(state[card.dataset.id], {karar: v, src: "user"});
  paint(card); counts(); save(); applyFilter();
}
let active = 0;
function activate(i) {
  cards[active]?.classList.remove("active");
  active = Math.max(0, Math.min(cards.length - 1, i));
  cards[active].classList.add("active");
  cards[active].scrollIntoView({block: "nearest", behavior: "smooth"});
}
cards.forEach((card, i) => {
  paint(card);
  card.addEventListener("click", () => activate(i));
  card.querySelectorAll("input[type=radio]").forEach(r => r.addEventListener("change", () => setKarar(card, r.value)));
  card.querySelectorAll("input[data-f]").forEach(inp => inp.addEventListener("input", () => {
    state[card.dataset.id][inp.dataset.f] = inp.value.trim(); save(); }));
});
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT" || e.metaKey || e.ctrlKey) return;
  const map = {f:"frontal", o:"oblique", m:"coklu", "ç":"coklu", p:"kismi", e:"ele"};
  if (map[e.key]) { setKarar(cards[active], map[e.key]); nextVisible(1); }
  else if (e.key === "Enter") { setKarar(cards[active], state[cards[active].dataset.id].karar); nextVisible(1); }
  else if (e.key === "j" || e.key === "ArrowRight") nextVisible(1);
  else if (e.key === "k" || e.key === "ArrowLeft") nextVisible(-1);
});
function nextVisible(step) {
  for (let i = active + step; i >= 0 && i < cards.length; i += step)
    if (cards[i].style.display !== "none") return activate(i);
}
const filterEl = document.getElementById("filter");
function applyFilter() {
  const f = filterEl.value;
  cards.forEach(card => {
    const it = ITEMS.find(x => x.id === card.dataset.id), k = state[it.id].karar;
    const s = state[it.id];
    const show = f === "all" || (f === "none" && !k) || (f === "auto" && it.auto !== "gec") || f === k
      || (f === "unchecked" && s.src === "claude")
      || (f === "lowconf" && (it.conf === "orta" || it.conf === "dusuk"))
      || (f === "diff" && it.sug && k !== it.sug);
    card.style.display = show ? "" : "none";
  });
  document.querySelectorAll(".grid").forEach(g => {
    const vis = [...g.children].some(c => c.style.display !== "none");
    g.style.display = vis ? "" : "none"; g.previousElementSibling.style.display = vis ? "" : "none";
  });
}
filterEl.addEventListener("change", applyFilter);
document.getElementById("export").addEventListener("click", () => {
  const cols = ["pageid", "karar", "bolge", "kilim_no", "not", "kaynak", "oneri"];
  const q = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [cols.join(",")].concat(ITEMS.map(it => {
    const s = state[it.id];
    return [it.id, s.karar, s.bolge, s.kilim_no, s.not, s.src, it.sug].map(q).join(",");
  }));
  const blob = new Blob(["﻿" + lines.join("\n") + "\n"], {type: "text/csv;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "secim_commons.csv"; a.click();
});
counts(); activate(0);
</script></body></html>
"""


if __name__ == "__main__":
    sys.exit(main())
