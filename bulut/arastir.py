"""İçerik araştırması: neyin etkileşim aldığını bulur, hesap için günlük strateji özeti çıkarır.

Kaynaklar (hangisi erişilebilirse; biri olmazsa diğerleriyle devam):
1. Hesabın kendi gönderileri — beğeni/yorum sayısına göre en iyi ve en zayıflar (resmi API, instagram_basic).
2. Hashtag araştırması — konuyla ilgili etiketlerde en popüler gönderiler (ig_hashtag_search + top_media;
   Meta bu özelliği her uygulamaya açmıyor, izin yoksa atlanır).
3. Türkiye gündemi — Google Trends günlük trend başlıkları (herkese açık RSS).
4. Takvim — bugünün tarihi; model yaklaşan özel günleri (Kandil, Anneler Günü vb.) değerlendirir.

Sonuç: veri/strateji/<hesap>.json — {zaman, ozet, kaynaklar}. Günde bir kez yenilenir.
"""
import datetime as dt
import re
import urllib.request
import xml.etree.ElementTree as ET

from instagram import IgHata
from ortak import VERI, oku, simdi, token, yaz, zaman_oku

KLASOR = VERI / "strateji"

SISTEM = """Sen Türkiye pazarını iyi bilen bir Instagram büyüme stratejistisin. Verilen verilerden somut,
uygulanabilir sonuçlar çıkarırsın; veri yoksa sektör bilgini kullanırsın ama bunu belirtirsin. Sadece JSON verirsin."""

ISTEM = """Hesap: {kullanici}
Konu: {konu}
Hedef kitle: {hedef}
Bugün: {tarih}

A) Hesabın kendi gönderileri (etkileşime göre):
{kendi}

B) İlgili hashtag'lerde şu an popüler gönderiler:
{hashtag}

C) Türkiye gündemi (Google Trends — yalnızca hesabın konusuyla doğal bağ kurulabilenleri kullan, zorlama):
{gundem}

Bunları analiz et ve önümüzdeki günlerin içerik stratejisini çıkar. JSON alanları:
- "ozet": 3-5 cümle, ne işe yarıyor ne yaramıyor
- "temalar": en çok etkileşim beklenen 5-8 içerik teması (kısa)
- "kancalar": ilk saniyede/ilk satırda dikkat çeken 5 açılış cümlesi kalıbı
- "formatlar": hangi format (Reels/carousel/tek görsel) hangi temada daha iyi, kısaca
- "etiketler": {{"genis": [3-4 büyük etiket], "orta": [5-6 orta], "nis": [5-6 niş]}} — Türkiye'de gerçekten
  kullanılan, doğal yazılmış etiketler (uydurma bileşik kelimeler değil)
- "ozel_gunler": önümüzdeki 14 gündeki, hesabın konusuna ve kitlesine UYGUN özel günler ve içerik fikri (yoksa []).
  UYDURMA: yalnızca tarihinden emin olduğun, Türkiye'de bilinen günleri yaz. Hicri takvime bağlı günlerde
  (kandiller, bayramlar) tarihten emin değilsen "(tarihi Diyanet takviminden doğrula)" ekle.
- "gorsel_yonu": görsellerde hangi atmosfer/renk/sahnelerin bu kitlede iyi çalıştığı (insan yüzü olmadan)
- "kacin": kaçınılacak 3 şey"""


def kendi_performans(ig, ig_id, adet=30):
    try:
        medya = ig.get(f"{ig_id}/media", fields="id,caption,media_type,like_count,comments_count,timestamp",
                       limit=adet).get("data", [])
    except IgHata as e:
        return f"(alınamadı: {str(e)[:120]})", []
    if not medya:
        return "(henüz gönderi yok)", []
    for m in medya:
        m["puan"] = int(m.get("like_count") or 0) + 3 * int(m.get("comments_count") or 0)
    sirali = sorted(medya, key=lambda m: m["puan"], reverse=True)
    ozet = lambda m: (f"[{m.get('media_type')}] beğeni {m.get('like_count', 0)}, yorum {m.get('comments_count', 0)}: "  # noqa: E731
                      f"{(m.get('caption') or '').replace(chr(10), ' ')[:140]}")
    satirlar = ["EN İYİLER:"] + [ozet(m) for m in sirali[:5]]
    if len(sirali) > 6:
        satirlar += ["EN ZAYIFLAR:"] + [ozet(m) for m in sirali[-3:]]
    return "\n".join(satirlar), sirali[:5]


def hashtag_populer(ig, ig_id, etiketler, adet=3):
    satirlar = []
    for et in etiketler[:adet]:
        et = et.lstrip("#").strip()
        if not et:
            continue
        try:
            hid = ig.get("ig_hashtag_search", user_id=ig_id, q=et).get("data", [{}])[0].get("id")
            if not hid:
                continue
            top = ig.get(f"{hid}/top_media", user_id=ig_id,
                         fields="caption,media_type,like_count,comments_count", limit=8).get("data", [])
        except (IgHata, IndexError) as e:
            if "permission" in str(e).lower() or "(#10)" in str(e) or "#200" in str(e):
                return "(hashtag araştırması bu uygulamada kapalı — Meta izni yok)"
            continue
        for m in sorted(top, key=lambda m: int(m.get("like_count") or 0), reverse=True)[:4]:
            satirlar.append(f"#{et} [{m.get('media_type')}] beğeni {m.get('like_count', '?')}, yorum "
                            f"{m.get('comments_count', '?')}: {(m.get('caption') or '').replace(chr(10), ' ')[:140]}")
    return "\n".join(satirlar) or "(veri yok)"


def gundem(adet=20):
    try:
        req = urllib.request.Request("https://trends.google.com/trending/rss?geo=TR",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            kok = ET.fromstring(r.read())
        return [i.findtext("title") for i in kok.iter("item")][:adet]
    except Exception as e:  # noqa — gündem olmadan da strateji çıkar
        print(f"gündem alınamadı: {e}", flush=True)
        return []


def hesap_etiketleri(hesap):
    """Hesabın konusundan ve geçmiş gönderilerden aday hashtag'ler."""
    from ortak import gonderiler
    sayac = {}
    for g in gonderiler(hesap["ad"])[-15:]:
        for et in re.findall(r"#(\w+)", g.get("metin", "")):
            sayac[et.lower()] = sayac.get(et.lower(), 0) + 1
    return [e for e, _ in sorted(sayac.items(), key=lambda x: -x[1])][:5]


def strateji(llm, hesap, ig=None, zorla=False):
    """Güncel stratejiyi döner; 20 saatten eskiyse yeniden araştırır."""
    yol = KLASOR / f"{hesap['ad']}.json"
    eski = oku(yol)
    if eski and not zorla:
        z = zaman_oku(eski.get("zaman"))
        if z and simdi() - z < dt.timedelta(hours=20):
            return eski
    kendi, hashtag_metni = "(Instagram bağlı değil)", "(Instagram bağlı değil)"
    if ig is None and token(hesap):
        from paylas import istemci
        ig = istemci(hesap, token(hesap))
    if ig is not None:
        try:
            from paylas import ig_id
            hid = ig_id(ig, hesap)
            kendi, _ = kendi_performans(ig, hid)
            hashtag_metni = hashtag_populer(ig, hid, hesap_etiketleri(hesap) or
                                            [w for w in re.findall(r"\w+", hesap.get("konu", ""))][:3])
        except IgHata as e:
            kendi = f"(alınamadı: {str(e)[:120]})"
    trend = gundem()
    d = llm.json_sor(SISTEM, ISTEM.format(
        kullanici=hesap.get("kullanici") or hesap["ad"], konu=hesap.get("konu", ""),
        hedef=hesap.get("hedef") or "genel", tarih=simdi().strftime("%d.%m.%Y %A"),
        kendi=kendi, hashtag=hashtag_metni, gundem="\n".join(f"- {t}" for t in trend) or "(alınamadı)"), 0.5)
    kayit = {"zaman": simdi().isoformat(), "strateji": d,
             "kaynaklar": {"kendi": kendi[:1500], "hashtag": hashtag_metni[:1500], "gundem": trend}}
    yaz(yol, kayit)
    return kayit


def istem_metni(kayit):
    """Strateji kaydını üretim istemine eklenecek kısa metne çevirir."""
    if not kayit:
        return ""
    s = kayit.get("strateji") or {}
    parca = []
    for anahtar, baslik in (("ozet", "Analiz"), ("temalar", "En iyi temalar"), ("kancalar", "Açılış kalıpları"),
                            ("formatlar", "Format önerisi"), ("ozel_gunler", "Yaklaşan özel günler"),
                            ("gorsel_yonu", "Görsel yönü"), ("kacin", "Kaçın")):
        v = s.get(anahtar)
        if v:
            parca.append(f"{baslik}: {v if isinstance(v, str) else '; '.join(map(str, v))}")
    e = s.get("etiketler") or {}
    if isinstance(e, dict) and e:
        parca.append("Etiket havuzu: " + " ".join(sum((list(map(str, e.get(k, []))) for k in ("genis", "orta", "nis")), [])))
    return "\n".join(parca)


def main():
    import argparse

    from llm import Llm
    from ortak import hesaplar, ozet_yaz
    ap = argparse.ArgumentParser()
    ap.add_argument("--hesap", default="")
    a = ap.parse_args()
    llm = Llm()
    for h in hesaplar(a.hesap):
        k = strateji(llm, h, zorla=True)
        ozet_yaz(f"**{h['ad']}**: {(k.get('strateji') or {}).get('ozet', '')}")


if __name__ == "__main__":
    main()
