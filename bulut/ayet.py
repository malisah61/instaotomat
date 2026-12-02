"""Kur'an ayetleri: metin ve meal yapay zekâya YAZDIRILMAZ; doğrulanmış kaynaktan birebir alınır.

Yapay zekâ yalnızca referans seçer ("2:153"). Arapça metin (Osmanlı mushaf yazımı) ve Diyanet İşleri meali
api.alquran.cloud'dan çekilir. Alınamazsa ayet kullanılmaz (uydurma metin asla yayınlanmaz).
"""
import json
import re
import urllib.request

KAYNAK = "https://api.alquran.cloud/v1/ayah/{ref}/editions/quran-uthmani,tr.diyanet"
SURE_ADLARI_TR = {}  # API'nin İngilizce adı yerine Türkçe ad gerekirse buraya eklenebilir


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
    sure_adi = SURE_ADLARI_TR.get(sure) or tr.get("surah", {}).get("englishName") or f"Sure {sure}"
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
