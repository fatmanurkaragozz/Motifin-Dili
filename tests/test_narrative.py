"""Anlatı testleri (K-025). Çalıştırma: python -m tests.test_narrative"""
from __future__ import annotations

from src.knowledge import load_knowledge_base
from src.narrative import build_narrative, narrative_markdown

KB = load_knowledge_base()
KB_RAW_THEMES = None


def _kb_themes() -> list[str]:
    import json
    from src.config import KNOWLEDGE_BASE_PATH
    return json.loads(KNOWLEDGE_BASE_PATH.read_text(encoding="utf-8"))["temalar"]


def test_every_sentence_is_a_sourced_kb_interpretation():
    n = build_narrative({"goz": 12, "muska": 4, "kupe": 3, "hayat_agaci": 2, "elibelinde": 1}, KB)
    assert n["temalar"]
    for t in n["temalar"]:
        for c in t["cumleler"]:
            texts = [y["yorum"] for y in KB["motifler"][c["motif"]]["yorumlar"]]
            assert c["metin"] in texts, c["metin"]          # uydurma metin yok
            assert c["kaynak"] and c["kaynak_kisa"]          # her cümlenin kaynağı var
            assert t["tema"] in next(y for y in KB["motifler"][c["motif"]]["yorumlar"]
                                     if y["yorum"] == c["metin"])["temalar"]


def test_unknown_classes_get_no_meaning():
    n = build_narrative({"diger": 5, "bilinmeyen": 2}, KB)
    assert n["temalar"] == [] and n["motifler"] == []
    assert set(n["yorumsuz"]) == {"diger", "bilinmeyen"}
    assert "tanınmadı" in n["ozet"]


def test_empty():
    n = build_narrative({}, KB)
    assert n["temalar"] == [] and n["yorumsuz"] == []


def test_no_interpretation_repeated_and_themes_sorted():
    n = build_narrative({"goz": 9, "kus": 5, "hayat_agaci": 4, "elibelinde": 2}, KB)
    seen = [(c["motif"], c["metin"]) for t in n["temalar"] for c in t["cumleler"]]
    assert len(seen) == len(set(seen))
    w = [t["agirlik"] for t in n["temalar"]]
    assert w == sorted(w, reverse=True)


def test_equal_weight_themes_follow_kb_order():
    n = build_narrative({"goz": 12, "muska": 4}, KB)          # Koruma ve Şans eşit ağırlıkta
    order = KB["temalar"]
    names = [t["tema"] for t in n["temalar"]]
    for a, b in zip(n["temalar"], n["temalar"][1:]):
        if a["agirlik"] == b["agirlik"]:
            assert order.index(a["tema"]) < order.index(b["tema"]), names
    assert names[0] == "Koruma", names


def test_theme_weights_list_every_theme():
    n = build_narrative({"el_parmak_tarak": 25, "kurt_agzi": 17, "goz": 15, "kocboynuzu": 9}, KB)
    listed = {t["tema"] for t in n["tema_agirliklari"]}
    assert "Evlilik, aşk ve aile" in listed                  # tarak ve koçboynuzu evlilikle ilişkili
    assert {t["tema"] for t in n["temalar"]} <= listed


def test_direct_sources_come_first():
    n = build_narrative({"elibelinde": 3}, KB, per_motif=1)
    first = n["temalar"][0]["cumleler"][0]
    assert first["dogrulama"] == "dogrudan"


def test_kb_themes_valid():
    allowed = set(_kb_themes())
    for m in KB["motifler"].values():
        for y in m["yorumlar"]:
            assert y.get("temalar") and set(y["temalar"]) <= allowed, (m["id"], y["yorum"][:40])


def test_markdown_contains_warning_and_sources():
    md = narrative_markdown(build_narrative({"muska": 2}, KB))
    assert "kesin anlamlar değil" in md and "[" in md


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("geçti ", t.__name__)
    print(f"{len(tests)}/{len(tests)} test geçti")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
