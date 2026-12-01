"""Aşama 6: Bilgi tabanı eşleştirme.

Tanınan motif `data/bilgi_tabani.json` ile eşleştirilir. Sistem "kesin anlam" vermez.
Yorumlar bölgeye göre değiştiği için kaynağıyla birlikte "bilinen yorumlar" sunar.
Kaynağı doğrulanmamış yorumlar açıkça işaretlenir.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.config import KNOWLEDGE_BASE_PATH

UNVERIFIED = "doğrulanmadı"


def load_knowledge_base(path: Path = KNOWLEDGE_BASE_PATH) -> dict:
    """Bilgi tabanını okur ve motifleri id'ye göre sözlük olarak döndürür."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {m["id"]: m for m in data["motifler"]}


def get_interpretations(kb: dict, motif_id: str) -> list[dict]:
    """Bir motifin kayıtlı yorumları. Motif yoksa boş liste."""
    motif = kb.get(motif_id)
    return list(motif.get("yorumlar", [])) if motif else []


def format_interpretations(kb: dict, motif_id: str) -> str:
    """Kullanıcıya gösterilecek metin: bilinen yorumlar, kaynakları ve uyarı."""
    motif = kb.get(motif_id)
    if motif is None:
        return f"'{motif_id}' bilgi tabanında yok."
    name = motif["adlar"]["tr"]
    items = get_interpretations(kb, motif_id)
    if not items:
        return f"{name}: Bilgi tabanında henüz kaynaklı bir yorum yok."

    lines = [f"{name} motifi için bilinen yorumlar:"]
    for item in items:
        source = item.get("kaynak", UNVERIFIED)
        if isinstance(source, dict):
            source = ", ".join(v for v in (source.get("kunye"), source.get("sayfa")) if v)
        region = item.get("bolge") or "genel"
        lines.append(f"- {item['yorum']} (bölge: {region}; kaynak: {source})")
    lines.append("Not: Motif yorumları bölgeye ve dokuyana göre değişir. "
                 "Bunlar kesin anlamlar değil, literatürde geçen yorumlardır.")
    return "\n".join(lines)
