"""Aşama 6: Bilgi tabanı eşleştirme (kararlar K-021).

Tanınan motif `data/bilgi_tabani.json` ile eşleştirilir. Sistem "kesin anlam" vermez.
Yorumlar bölgeye ve dokuyana göre değiştiği için kaynağıyla birlikte "bilinen yorumlar" sunar.

Kaynak durumları:
- doğrudan: kaynak bu proje kapsamında okundu (ör. Kültür Portalı sayfası).
- ikincil atıf: kaynağa başka bir kaynak (ör. Wikipedia) üzerinden ulaşıldı; künye ve sayfa
  birincil kaynaktan doğrulanmalı. Kullanıcıya açıkça belirtilir.
- doğrulanmadı: kaynağı bulunamayan yorum (kaynak alanı "doğrulanmadı").
"""
from __future__ import annotations

import json
from pathlib import Path

from src.config import KNOWLEDGE_BASE_PATH

UNVERIFIED = "doğrulanmadı"
STATUS_TEXT = {"dogrudan": "", "ikincil_atif": "ikincil atıf, sayfa doğrulanmadı"}


def load_knowledge_base(path: Path = KNOWLEDGE_BASE_PATH) -> dict:
    """Bilgi tabanını okur. Dönüş: {"motifler": {id: motif}, "kaynaklar": {...}, "genel_uyarilar": [...]}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"motifler": {m["id"]: m for m in data["motifler"]},
            "kaynaklar": data.get("kaynaklar", {}),
            "genel_uyarilar": data.get("genel_uyarilar", []),
            "temalar": data.get("temalar", []),
            "surum": data.get("surum", "")}


def get_interpretations(kb: dict, motif_id: str) -> list[dict]:
    """Bir motifin kayıtlı yorumları. Motif yoksa boş liste."""
    motif = kb["motifler"].get(motif_id)
    return list(motif.get("yorumlar", [])) if motif else []


def source_text(kb: dict, source) -> str:
    """Kaynak alanını okunur künyeye çevirir (sayfa ve 'üzerinden' bilgisiyle)."""
    if not isinstance(source, dict):
        return str(source or UNVERIFIED)
    ref = kb["kaynaklar"].get(source.get("id", ""), {})
    # künyeler noktayla biter; "; " ile birleştirirken ".;" olmasın
    parts = [(ref.get("kunye") or source.get("id", UNVERIFIED)).rstrip(".")]
    if source.get("sayfa") and "s. " not in parts[0]:
        parts.append(f"s. {source['sayfa']}")
    if source.get("uzerinden"):
        via = kb["kaynaklar"].get(source["uzerinden"], {}).get("kunye", source["uzerinden"]).rstrip(".")
        parts.append(f"{via} üzerinden")
    if ref.get("url") and not source.get("uzerinden"):
        parts.append(ref["url"])
    return "; ".join(parts)


def format_interpretations(kb: dict, motif_id: str) -> str:
    """Kullanıcıya gösterilecek metin: bilinen yorumlar, kaynakları ve uyarılar."""
    motif = kb["motifler"].get(motif_id)
    if motif is None:
        return f"'{motif_id}' bilgi tabanında yok."
    name = motif["adlar"]["tr"]
    items = get_interpretations(kb, motif_id)
    if not items:
        return f"{name}: Bilgi tabanında henüz kaynaklı bir yorum yok."
    lines = [f"{name} motifi için bilinen yorumlar:"]
    for item in items:
        status = STATUS_TEXT.get(item.get("dogrulama", ""), "")
        region = item.get("bolge") or "genel"
        src = source_text(kb, item.get("kaynak", UNVERIFIED))
        lines.append(f"- {item['yorum']} (bölge: {region}; kaynak: {src}"
                     + (f"; {status}" if status else "") + ")")
    lines.append("Not: Motif yorumları bölgeye ve dokuyana göre değişir. "
                 "Bunlar kesin anlamlar değil, kaynaklarda geçen yorumlardır.")
    return "\n".join(lines)


def verification_report(kb: dict) -> list[dict]:
    """Doğrulanması gereken yorumlar: ikincil atıflar ve kaynaksızlar (kullanıcıya listelenir)."""
    out = []
    for mid, motif in kb["motifler"].items():
        for item in motif.get("yorumlar", []):
            if item.get("dogrulama") != "dogrudan" or item.get("kaynak") == UNVERIFIED:
                src = item.get("kaynak", UNVERIFIED)
                out.append({"motif": mid, "yorum": item["yorum"],
                            "durum": UNVERIFIED if src == UNVERIFIED else item.get("dogrulama", ""),
                            "kaynak": source_text(kb, src)})
    return out
