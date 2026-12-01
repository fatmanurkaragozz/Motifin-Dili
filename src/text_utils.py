"""Metin yardımcıları (Türkçe karakter katlama, yer adı eşleştirme)."""
from __future__ import annotations

import re
import unicodedata

_TR_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâÂîÎûÛ", "iIsSgGuUoOcCaAiIuU")


def fold(text: str) -> str:
    """Türkçe karakterleri ASCII'ye katlayıp küçük harfe çevirir (eşleştirme için)."""
    text = unicodedata.normalize("NFKD", str(text or "").translate(_TR_FOLD))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


# Katlanmış ad → görüntülenecek ad. Kaynak metninde geçen yöre adlarını önermek için.
PLACES = {
    "konya": "Konya", "karapinar": "Karapınar", "denizli": "Denizli", "mut": "Mut",
    "malatya": "Malatya", "sarkisla": "Şarkışla", "hotamis": "Hotamış", "bergama": "Bergama",
    "aksaray": "Aksaray", "esme": "Eşme", "balikesir": "Balıkesir", "kayseri": "Kayseri",
    "sivas": "Sivas", "obruk": "Obruk", "afyon": "Afyon", "usak": "Uşak",
    "canakkale": "Çanakkale", "ayvacik": "Ayvacık", "fethiye": "Fethiye", "adana": "Adana",
    "nigde": "Niğde", "erzurum": "Erzurum", "kirsehir": "Kırşehir", "yahyali": "Yahyalı",
    "kars": "Kars", "van": "Van", "sivrihisar": "Sivrihisar", "aydin": "Aydın", "milas": "Milas",
    "isparta": "Isparta", "antalya": "Antalya", "ankara": "Ankara", "ladik": "Ladik",
    "karaman": "Karaman", "kozak": "Kozak", "yuntdag": "Yuntdağ", "reyhanli": "Reyhanlı",
    "hakkari": "Hakkari", "gaziantep": "Gaziantep", "adiyaman": "Adıyaman", "kagizman": "Kağızman",
    "bayburt": "Bayburt", "erzincan": "Erzincan", "elazig": "Elazığ", "diyarbakir": "Diyarbakır",
    "mucur": "Mucur", "eskisehir": "Eskişehir", "mugla": "Muğla", "kutahya": "Kütahya",
    "kalecik": "Kalecik",
    # Commons açıklamalarında görülen yazım hataları
    "balikisir": "Balıkesir", "adyaman": "Adıyaman",
}
_EAST_RE = re.compile(r"\b(east(?:ern)? anatolia\w*|dogu anadolu\w*)\b")
_PLACE_ALT = "|".join(sorted(PLACES, key=len, reverse=True))
# Köken bildiren kalıplar: "from Sivrihisar", "regione di Van", "Konya kilim(i)"
_ORIGIN_RE = re.compile(
    # Yalın "of/di" alınmaz: "Museum of Ankara" gibi müze adlarını köken sanmamak için.
    rf"\b(?:from|regione di|region of)\s+({_PLACE_ALT})\b"
    rf"|\b({_PLACE_ALT})\s+(?:kilim\w*|kelim\w*|cicim\w*)\b")
_ANY_PLACE_RE = re.compile(rf"\b({_PLACE_ALT})\b")


def suggest_region(text: str) -> tuple[str, str]:
    """Kaynak metninden yöre önerisi: (öneri, gerekçe).

    Öncelik "X'ten / X kilimi" gibi köken bildiren kalıplardadır. Yer adı yalnızca
    geçiyorsa (çoğunlukla müzenin bulunduğu şehir) öneri "?" ile işaretlenir.
    """
    t = fold(text)
    origin = [PLACES[a or b] for a, b in _ORIGIN_RE.findall(t)]
    if origin:
        return origin[0], "köken kalıbı"
    if _EAST_RE.search(t):
        return "Doğu Anadolu", "köken kalıbı"
    mentioned = [PLACES[m] for m in _ANY_PLACE_RE.findall(t)]
    if mentioned:
        return mentioned[0] + "?", "yalnızca yer adı geçiyor (müze konumu olabilir)"
    return "", ""
