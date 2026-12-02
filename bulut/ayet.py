"""Kur'an ayetleri: metin ve meal yapay zekâya YAZDIRILMAZ; doğrulanmış kaynaktan birebir alınır.

Yapay zekâ yalnızca referans seçer ("2:153"). Arapça metin (Osmanlı mushaf yazımı) ve Diyanet İşleri meali
api.alquran.cloud'dan çekilir. Alınamazsa ayet kullanılmaz (uydurma metin asla yayınlanmaz).
"""
import json
import re
import urllib.request

KAYNAK = "https://api.alquran.cloud/v1/ayah/{ref}/editions/quran-uthmani,tr.diyanet"
SURE_ADLARI_TR = {1: "Fatiha", 2: "Bakara", 3: "Al-i İmran", 4: "Nisa", 5: "Maide", 6: "En'am", 7: "A'raf", 8: "Enfal", 9: "Tevbe", 10: "Yunus", 11: "Hud", 12: "Yusuf", 13: "Ra'd", 14: "İbrahim", 15: "Hicr", 16: "Nahl", 17: "İsra", 18: "Kehf", 19: "Meryem", 20: "Taha", 21: "Enbiya", 22: "Hac", 23: "Mü'minun", 24: "Nur", 25: "Furkan", 26: "Şuara", 27: "Neml", 28: "Kasas", 29: "Ankebut", 30: "Rum", 31: "Lokman", 32: "Secde", 33: "Ahzab", 34: "Sebe", 35: "Fatır", 36: "Yasin", 37: "Saffat", 38: "Sad", 39: "Zümer", 40: "Mü'min", 41: "Fussilet", 42: "Şura", 43: "Zuhruf", 44: "Duhan", 45: "Casiye", 46: "Ahkaf", 47: "Muhammed", 48: "Fetih", 49: "Hucurat", 50: "Kaf", 51: "Zariyat", 52: "Tur", 53: "Necm", 54: "Kamer", 55: "Rahman", 56: "Vakıa", 57: "Hadid", 58: "Mücadele", 59: "Haşr", 60: "Mümtehine", 61: "Saf", 62: "Cuma", 63: "Münafikun", 64: "Teğabün", 65: "Talak", 66: "Tahrim", 67: "Mülk", 68: "Kalem", 69: "Hakka", 70: "Mearic", 71: "Nuh", 72: "Cin", 73: "Müzzemmil", 74: "Müddessir", 75: "Kıyame", 76: "İnsan", 77: "Mürselat", 78: "Nebe", 79: "Naziat", 80: "Abese", 81: "Tekvir", 82: "İnfitar", 83: "Mutaffifin", 84: "İnşikak", 85: "Büruc", 86: "Tarık", 87: "A'la", 88: "Gaşiye", 89: "Fecr", 90: "Beled", 91: "Şems", 92: "Leyl", 93: "Duha", 94: "İnşirah", 95: "Tin", 96: "Alak", 97: "Kadir", 98: "Beyyine", 99: "Zilzal", 100: "Adiyat", 101: "Karia", 102: "Tekasür", 103: "Asr", 104: "Hümeze", 105: "Fil", 106: "Kureyş", 107: "Maun", 108: "Kevser", 109: "Kafirun", 110: "Nasr", 111: "Tebbet", 112: "İhlas", 113: "Felak", 114: "Nas"}


class AyetHata(Exception):
    pass


def referans_coz(ref):
    """'2:153', '2/153', 'Bakara 153' gibi yazımlardan (sure, ayet) çıkarır; yalnızca sayısal biçim kabul edilir."""
    m = re.fullmatch(r"\s*(\d{1,3})\s*[:/.\s]\s*(\d{1,3})\s*", str(ref or ""))
    if not m:
        raise AyetHata(f"geçersiz ayet referansı: {ref!r}")
    sure, ayet = int(m.group(1)), int(m.group(2))
    if not (1 <= sure <= 114 and ayet >= 1):
        raise AyetHata(f"geçersiz ayet referansı: {ref!r}")
    return sure, ayet


def getir(ref, istek=None):
    """{'ref': '2:153', 'arapca': ..., 'meal': ..., 'sure_adi': ..., 'kaynak': ...} döner."""
    sure, ayet = referans_coz(ref)
    url = KAYNAK.format(ref=f"{sure}:{ayet}")
    try:
        if istek:
            d = istek(url)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "instaotomat"})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
    except Exception as e:  # noqa
        raise AyetHata(f"ayet alınamadı ({sure}:{ayet}): {e}") from None
    if d.get("code") != 200 or not isinstance(d.get("data"), list) or len(d["data"]) < 2:
        raise AyetHata(f"ayet bulunamadı: {sure}:{ayet}")
    ar = next((x for x in d["data"] if x.get("edition", {}).get("identifier") == "quran-uthmani"), None)
    tr = next((x for x in d["data"] if x.get("edition", {}).get("identifier") == "tr.diyanet"), None)
    if not ar or not tr or not tr.get("text"):
        raise AyetHata(f"ayet metni eksik: {sure}:{ayet}")
    sure_adi = SURE_ADLARI_TR.get(sure, f"{sure}.")
    return {"ref": f"{sure}:{ayet}", "sure": sure, "ayet": ayet, "arapca": ar["text"].strip(),
            "meal": tr["text"].strip(), "sure_adi": sure_adi,
            "kaynak": f"{sure_adi} Suresi {ayet}. ayet — Diyanet İşleri meali"}


def parcala(metin, parca_sayisi, en_fazla=9):
    """Meali sahne yazılarına böler (kelime sınırlarından, sırayı bozmadan)."""
    kelimeler = metin.split()
    if not kelimeler:
        return [""] * parca_sayisi
    boy = max(1, -(-len(kelimeler) // parca_sayisi))
    boy = max(boy, 1)
    parcalar = [" ".join(kelimeler[i:i + boy]) for i in range(0, len(kelimeler), boy)]
    if len(parcalar) > parca_sayisi:  # son parçaları birleştir
        parcalar = parcalar[:parca_sayisi - 1] + [" ".join(parcalar[parca_sayisi - 1:])]
    return parcalar + [""] * (parca_sayisi - len(parcalar))
