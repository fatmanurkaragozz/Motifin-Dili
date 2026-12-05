"""Bir kilimde bulunan motiflerden kaynaklı anlatı: "Bu kilimde anlatılanlar" (kararlar K-025).

Kural: kaynaksız anlam yazılmaz. Anlatı yalnızca `data/bilgi_tabani.json`'daki yorumların kendisinden,
sabit bir şablonla kurulur; dil modeli ya da serbest metin üretimi yoktur. Her cümle bilgi tabanındaki bir
yorumun aynısıdır ve kaynağıyla birlikte verilir.

Yapı:
- Özet: en sık görülen motifler ve adetleri.
- Temalar: bilgi tabanındaki `temalar` alanına göre (Koruma, Bereket ve doğurganlık …). Bir temanın ağırlığı,
  o temaya yorumu düşen motiflerin adetleri toplamıdır; temalar ağırlığa göre sıralanır.
- Bir yorum birden çok temaya ait olabilir ama anlatıda yalnızca bir kez, en ağır temasında geçer.
- Her motif için tema başına en çok `per_motif` yorum; doğrudan okunan kaynaklar önce gelir.
- Bilgi tabanında olmayan sınıflar (ör. "diger") özette sayılır ama onlar için anlam yazılmaz.
"""
from __future__ import annotations

from src.knowledge import load_knowledge_base, source_text

WARNING = ("Motif yorumları bölgeye ve dokuyana göre değişir. Bunlar kesin anlamlar değil, kaynaklarda geçen "
           "yorumlardır.")
VERIFICATION_ORDER = {"dogrudan": 0, "ikincil_atif": 1}


def _join_tr(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " ve " + items[-1]


def motif_name(kb: dict, motif_id: str) -> str:
    m = kb["motifler"].get(motif_id)
    return m["adlar"]["tr"] if m else motif_id


def build_narrative(counts: dict[str, int], kb: dict | None = None, max_motifs: int = 6,
                    per_motif: int = 2) -> dict:
    """`counts`: motif sınıfı → adet. Dönüş: {ozet, motifler, temalar, yorumsuz, uyari}."""
    kb = kb or load_knowledge_base()
    ranked = sorted(((m, int(n)) for m, n in counts.items() if n > 0), key=lambda kv: (-kv[1], kv[0]))
    known = [(m, n) for m, n in ranked if m in kb["motifler"]]
    unknown = [m for m, _ in ranked if m not in kb["motifler"]]
    top = known[:max_motifs]
    if top:
        parts = [f"{motif_name(kb, m).lower()} ({n})" for m, n in top]
        ozet = f"Bu kilimde en çok {_join_tr(parts)} {'motifi' if len(top) == 1 else 'motifleri'} görülüyor."
    else:
        ozet = "Bu kilimde bilgi tabanında yorumu olan bir motif tanınmadı."

    weights: dict[str, int] = {}
    for m, n in top:
        for t in {t for y in kb["motifler"][m]["yorumlar"] for t in y.get("temalar", [])}:
            weights[t] = weights.get(t, 0) + n
    theme_order = sorted(weights, key=lambda t: (-weights[t], kb.get("temalar", []).index(t)
                                                 if t in kb.get("temalar", []) else 99))
    used: set[tuple[str, int]] = set()
    themes = []
    for t in theme_order:
        sentences, motifs_in = [], []
        for m, n in top:
            cand = [(i, y) for i, y in enumerate(kb["motifler"][m]["yorumlar"])
                    if t in y.get("temalar", []) and (m, i) not in used]
            cand.sort(key=lambda iy: VERIFICATION_ORDER.get(iy[1].get("dogrulama", ""), 9))
            for i, y in cand[:per_motif]:
                used.add((m, i))
                src = y.get("kaynak")
                ref = kb["kaynaklar"].get(src.get("id"), {}) if isinstance(src, dict) else {}
                via = kb["kaynaklar"].get(src.get("uzerinden"), {}) if isinstance(src, dict) else {}
                short = ref.get("kisa") or (src.get("id") if isinstance(src, dict) else str(src))
                if via:
                    short += f", {via.get('kisa', src.get('uzerinden'))} üzerinden"
                sentences.append({"motif": m, "motif_adi": motif_name(kb, m), "metin": y["yorum"],
                                  "kaynak_kisa": short, "kaynak": source_text(kb, src),
                                  "dogrulama": y.get("dogrulama", ""), "bolge": y.get("bolge", "")})
            if cand[:per_motif]:
                motifs_in.append(m)
        if sentences:
            themes.append({"tema": t, "agirlik": weights[t], "motifler": motifs_in, "cumleler": sentences})
    # Cümlesi kalmamış olsa da kilimdeki tüm temalar (panelde "öne çıkan temalar" etiketleri)
    weight_list = [{"tema": t, "agirlik": weights[t]} for t in theme_order]
    return {"ozet": ozet, "motifler": [{"id": m, "ad": motif_name(kb, m), "adet": n} for m, n in top],
            "tema_agirliklari": weight_list, "temalar": themes, "yorumsuz": unknown, "uyari": WARNING}


def narrative_markdown(n: dict) -> str:
    """Anlatıyı okunur metne çevirir (bilgi.md ve testler için)."""
    lines = [n["ozet"], ""]
    for t in n["temalar"]:
        names = _join_tr([s for s in dict.fromkeys(c["motif_adi"] for c in t["cumleler"])])
        lines += [f"### {t['tema']} ({names})", ""]
        for c in t["cumleler"]:
            mark = "" if c["dogrulama"] == "dogrudan" else " · ikincil atıf"
            lines.append(f"- **{c['motif_adi']}:** {c['metin']} [{c['kaynak_kisa']}{mark}]")
        lines.append("")
    if n["yorumsuz"]:
        lines += [f"Yorumu olmayan sınıflar: {', '.join(n['yorumsuz'])}.", ""]
    lines.append(f"_{n['uyari']}_")
    return "\n".join(lines) + "\n"
