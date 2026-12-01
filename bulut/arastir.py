"""İçerik araştırması: neyin etkileşim aldığını bulur, hesap için günlük strateji özeti çıkarır.

Kaynaklar (hangisi erişilebilirse; biri olmazsa diğerleriyle devam):
1. Hesabın kendi gönderileri — beğeni/yorum sayısına göre en iyi ve en zayıflar (resmi API, instagram_basic).
2. Hashtag araştırması — konuyla ilgili etiketlerde en popüler gönderiler (ig_hashtag_search + top_media;
   Meta bu özelliği her uygulamaya açmıyor, izin yoksa atlanır).
3. Türkiye gündemi — Google Trends günlük trend başlıkları (herkese açık RSS).
4. Google ve YouTube aramaları — konudaki anahtar kelimeler için insanların gerçekte ne aradığı (otomatik tamamlama).
5. YouTube popüler videolar — son 30 günde Türkiye'de konuyla ilgili en çok izlenenler (YOUTUBE_ANAHTAR varsa).
6. Benzer/ilham hesaplar — Instagram'da konudaki popüler hesapların en çok beğeni alan gönderileri
   (resmi business_discovery; hesap ayarındaki "ilham hesapları" ya da modelin önerip API ile doğrulananlar).
7. Takvim — bugünün tarihi; model yaklaşan özel günleri değerlendirir.

Sonuç: veri/strateji/<hesap>.json — {zaman, ozet, kaynaklar}. Günde bir kez yenilenir.
"""
import datetime as dt
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from instagram import IgHata
from ortak import VERI, oku, simdi, sirlar, token, yaz, zaman_oku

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

D) İnsanların Google'da ve YouTube'da bu konuda gerçekte aradıkları (otomatik tamamlama):
{aramalar}

E) YouTube'da son 30 günde Türkiye'de konuyla ilgili en çok izlenen videolar:
{youtube}

F) Instagram'da bu konudaki popüler hesapların en çok beğeni alan gönderileri:
{rakipler}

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
- "kacin": kaçınılacak 3 şey
- "trend_fikirler": D, E ve F'deki GERÇEK verilere dayanan 5 somut içerik fikri (hangi veriden çıktığını yaz)"""

HAZIRLIK = """Instagram hesabı: {kullanici}
Konu: {konu}

1) Bu konuda Türkiye'de insanların Google/YouTube'da arayacağı 6 kısa Türkçe anahtar kelime ver (1-3 kelime).
2) Türkiye'de bu konuda içerik üreten, bildiğin, gerçekten var olan 6 popüler Instagram hesabının kullanıcı adını ver
   (emin değilsen yazma; sonradan API ile doğrulanacak).
Cevap: {{"kelimeler": [...], "hesaplar": [...]}}"""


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


def _json_al(url, zaman=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=zaman) as r:
        ham = r.read()
    for kod in ("utf-8", "iso-8859-9"):
        try:
            return json.loads(ham.decode(kod))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    return None


def arama_onerileri(kelimeler):
    """Google ve YouTube otomatik tamamlama: insanların gerçekte yazdığı aramalar."""
    satirlar = []
    for k in kelimeler[:6]:
        for kaynak, ek in (("Google", ""), ("YouTube", "&ds=yt")):
            try:
                d = _json_al("https://suggestqueries.google.com/complete/search?client=firefox&hl=tr&gl=tr&oe=utf-8"
                             f"&q={urllib.parse.quote(k)}{ek}")
                oneriler = [o for o in (d[1] if d and len(d) > 1 else []) if o.lower() != k.lower()][:8]
            except Exception as e:  # noqa
                print(f"{kaynak} önerisi alınamadı ({k}): {e}", flush=True)
                continue
            if oneriler:
                satirlar.append(f"{kaynak} '{k}': " + " | ".join(oneriler))
    return "\n".join(satirlar) or "(alınamadı)"


def youtube_populer(kelimeler, anahtar):
    if not anahtar:
        return "(YOUTUBE_ANAHTAR yok — bu bölüm atlandı)"
    sonra = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    videolar = {}
    for k in kelimeler[:3]:
        q = urllib.parse.urlencode({"part": "snippet", "q": k, "type": "video", "regionCode": "TR",
                                    "relevanceLanguage": "tr", "order": "viewCount", "publishedAfter": sonra,
                                    "maxResults": 8, "key": anahtar})
        try:
            d = _json_al(f"https://www.googleapis.com/youtube/v3/search?{q}")
            for v in (d or {}).get("items", []):
                videolar[v["id"]["videoId"]] = v["snippet"]["title"]
        except Exception as e:  # noqa
            return f"(YouTube araması başarısız: {str(e)[:120]})"
    if not videolar:
        return "(sonuç yok)"
    try:
        q = urllib.parse.urlencode({"part": "statistics", "id": ",".join(list(videolar)[:40]), "key": anahtar})
        ist = {v["id"]: v["statistics"] for v in (_json_al(f"https://www.googleapis.com/youtube/v3/videos?{q}") or {}).get("items", [])}
    except Exception:  # noqa
        ist = {}
    sirali = sorted(videolar.items(), key=lambda x: -int(ist.get(x[0], {}).get("viewCount", 0)))[:12]
    return "\n".join(f"{int(ist.get(i, {}).get('viewCount', 0)):,} izlenme: {b}".replace(",", ".") for i, b in sirali)


def rakip_analiz(ig, ig_id, kullanicilar):
    """Resmi business_discovery: başka profesyonel hesapların herkese açık gönderi istatistikleri."""
    satirlar, dogrulanan = [], []
    for k in kullanicilar[:6]:
        k = k.strip().lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", k):
            continue
        alan = (f"business_discovery.username({k}){{username,followers_count,media.limit(25)"
                "{caption,media_type,like_count,comments_count,timestamp}}")
        try:
            bd = ig.get(ig_id, fields=alan).get("business_discovery", {})
        except IgHata:
            continue  # hesap yok, kişisel hesap ya da izin yok
        dogrulanan.append(k)
        medya = sorted(bd.get("media", {}).get("data", []), key=lambda m: -int(m.get("like_count") or 0))[:3]
        satirlar.append(f"@{k} ({bd.get('followers_count', '?')} takipçi):")
        for m in medya:
            satirlar.append(f"  [{m.get('media_type')}] beğeni {m.get('like_count', '?')}, yorum {m.get('comments_count', '?')}: "
                            f"{(m.get('caption') or '').replace(chr(10), ' ')[:150]}")
    return "\n".join(satirlar) or "(doğrulanabilen hesap yok)", dogrulanan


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
    kendi, hashtag_metni, rakip_metni = "(Instagram bağlı değil)", "(Instagram bağlı değil)", "(Instagram bağlı değil)"
    try:
        hz = llm.json_sor("Sadece JSON verirsin.", HAZIRLIK.format(kullanici=hesap.get("kullanici") or hesap["ad"],
                                                                     konu=hesap.get("konu", "")), 0.3)
    except (Exception, SystemExit):  # noqa
        hz = {}
    kelimeler = [str(k) for k in (hz.get("kelimeler") or [])][:6] or re.findall(r"\w{4,}", hesap.get("konu", ""))[:4]
    ilham = [h.strip() for h in str(hesap.get("ilham_hesaplar", "")).replace(",", " ").split() if h.strip()]
    adaylar = ilham + [str(h) for h in (hz.get("hesaplar") or []) if str(h) not in ilham]
    if ig is None and token(hesap):
        from paylas import istemci
        ig = istemci(hesap, token(hesap))
    if ig is not None:
        try:
            from paylas import ig_id
            hid = ig_id(ig, hesap)
            kendi, _ = kendi_performans(ig, hid)
            hashtag_metni = hashtag_populer(ig, hid, hesap_etiketleri(hesap) or
                                            [w.replace(" ", "") for w in kelimeler][:3])
            rakip_metni, _ = rakip_analiz(ig, hid, adaylar)
        except IgHata as e:
            kendi = f"(alınamadı: {str(e)[:120]})"
    trend = gundem()
    aramalar = arama_onerileri(kelimeler)
    youtube = youtube_populer(kelimeler, sirlar().get("YOUTUBE_ANAHTAR", ""))
    d = llm.json_sor(SISTEM, ISTEM.format(
        kullanici=hesap.get("kullanici") or hesap["ad"], konu=hesap.get("konu", ""),
        hedef=hesap.get("hedef") or "genel", tarih=simdi().strftime("%d.%m.%Y %A"),
        kendi=kendi, hashtag=hashtag_metni, gundem="\n".join(f"- {t}" for t in trend) or "(alınamadı)",
        aramalar=aramalar, youtube=youtube, rakipler=rakip_metni), 0.5)
    kayit = {"zaman": simdi().isoformat(), "strateji": d,
             "kaynaklar": {"kendi": kendi[:1500], "hashtag": hashtag_metni[:1500], "gundem": trend,
                           "aramalar": aramalar[:2000], "youtube": youtube[:1500], "rakipler": rakip_metni[:2000],
                           "kelimeler": kelimeler}}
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
                            ("gorsel_yonu", "Görsel yönü"), ("kacin", "Kaçın"), ("trend_fikirler", "Trend fikirler")):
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
