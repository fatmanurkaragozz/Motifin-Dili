#!/usr/bin/env python3
"""Etiketleme için motif rehberi sayfası: her sınıfa Commons "Kilim motifs" çizimleri.

Görseller indirilmez; küçük resimler tarayıcıda Wikimedia'dan yüklenir. Sayfada yalnızca motifin
adı ve çizimi vardır. Anlam/yorum kaynak gerektirir ve bilgi tabanına aittir (Adım 10).

Çıktı: kilim_dataset/candidates/motif_rehberi.html
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import CANDIDATES_DIR  # noqa: E402
from src.io_utils import read_csv_rows  # noqa: E402
from src.motifs import MOTIF_CLASSES  # noqa: E402

# Sınıf → (Türkçe ad, Commons dosya adı parçaları)
REFERENCES = {
    "elibelinde": ("Elibelinde", ["Elibelinde"]),
    "kocboynuzu": ("Koçboynuzu", ["Ram's Horn"]),
    "kurt_agzi": ("Kurt ağzı", ["Wolf's Mouth"]),
    "el_parmak_tarak": ("El, parmak, tarak", ["Comb Kilim"]),
    "goz": ("Göz", ["Eye Kilim"]),
    "hac": ("Haç", ["Cross Kilim"]),
    "yildiz": ("Yıldız", ["Star Kilim"]),
    "cengel": ("Çengel", ["Hook Kilim"]),
    "muska": ("Muska", ["Amulet Kilim"]),
    "su_yolu": ("Su yolu", ["Running Water"]),
    "akrep": ("Akrep", ["Scorpion kilim"]),
    "hayat_agaci": ("Hayat ağacı", ["Tree of Life"]),
    "kupe": ("Küpe", ["Earring Kilim"]),
}
KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "a", "h", "e", "d"]


def main() -> int:
    rows = [r for r in read_csv_rows(CANDIDATES_DIR / "candidates_commons.csv") if r["on_durum"] == "motif_ornegi"]
    cards = []
    for key_no, cls in zip(KEYS, MOTIF_CLASSES):
        if cls not in REFERENCES:
            cards.append(f'<section><h2><kbd>{key_no}</kbd> Diğer</h2><p>Listede olmayan ama belirgin '
                         'motifler. İsteğe bağlı; emin değilsen etiketleme.</p></section>')
            continue
        name, needles = REFERENCES[cls]
        refs = [r for r in rows if any(n in r["dosya_adi"] for n in needles)]
        figs = "".join(
            f'<figure><a href="{html.escape(r["sayfa_url"])}" target="_blank" rel="noopener">'
            f'<img loading="lazy" referrerpolicy="no-referrer" src="{html.escape(r["thumb_url"])}" alt=""></a>'
            f'<figcaption>{html.escape(r["dosya_adi"])}<br><small>{html.escape(r["lisans"])} · '
            f'{html.escape(r["yazar"][:60])}</small></figcaption></figure>' for r in refs)
        cards.append(f'<section><h2><kbd>{key_no}</kbd> {html.escape(name)} <small>({cls})</small></h2>'
                     f'<div class="row">{figs or "<p>Çizim bulunamadı.</p>"}</div></section>')
    page = f"""<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Motif Rehberi</title>
<style>
:root {{ --bg:#faf8f5; --fg:#1f1d1a; --muted:#6b665e; --card:#fff; --line:#e4dfd7; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#191816; --fg:#ece8e1; --muted:#a39d93; --card:#232120; --line:#36332f; }} }}
body {{ margin:0; padding:16px; font:14px/1.45 system-ui, sans-serif; background:var(--bg); color:var(--fg); }}
h1 {{ font-size:20px; margin:0 0 4px; }} p {{ color:var(--muted); margin:4px 0 12px; max-width:70ch; }}
section {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px; margin-bottom:12px; }}
h2 {{ font-size:16px; margin:0 0 8px; }} h2 small {{ color:var(--muted); font-weight:normal; }}
kbd {{ display:inline-block; min-width:1.4em; text-align:center; border:1px solid var(--line); border-radius:4px; padding:0 4px; }}
.row {{ display:flex; flex-wrap:wrap; gap:10px; }}
figure {{ margin:0; width:200px; }} figure img {{ width:200px; height:140px; object-fit:contain; background:#0001; }}
figcaption {{ font-size:12px; word-break:break-word; }} figcaption small {{ color:var(--muted); }}
</style></head><body>
<h1>Motif rehberi (etiketleme için)</h1>
<p>Etiketleme aracında sınıfı alttaki çubuğa tıklayarak ya da kısayol tuşuyla seçersin. Çizimler Wikimedia Commons "Kilim motifs"
kategorisinden; bağlantı dosya sayfasına gider. Motiflerin anlamları burada yok: yorumlar kaynak
gerektirir ve bilgi tabanında, kaynaklarıyla birlikte yer alacak.</p>
<p><b>Kural:</b> yalnızca tamamı görünen, belirgin motifleri kutula; kutu motifi sıkıca sarsın.
Kenarda kesik motifleri atla. Emin olmadığını etiketleme. Etiketlenmeyen bölgeler model için
otomatik olarak "motif değil" örneği olur.</p>
{''.join(cards)}
</body></html>"""
    out = CANDIDATES_DIR / "motif_rehberi.html"
    out.write_text(page, encoding="utf-8")
    print(f"Yazıldı: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
