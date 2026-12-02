"""Bulut betiklerinin ağsız testleri: python3 -m unittest discover test"""
import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bulut"))

import ortak  # noqa: E402


class GeciciVeri(unittest.TestCase):
    """Her test boş bir veri/medya klasörüyle çalışır."""

    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.eski = (ortak.VERI, ortak.GONDERILER, ortak.MEDYA)
        ortak.VERI, ortak.GONDERILER, ortak.MEDYA = self.t / "veri", self.t / "veri/gonderiler", self.t / "medya"
        for mod in ("uret", "paylas", "yorum", "jeton"):
            m = sys.modules.get(mod)
            if m:
                for ad in ("VERI", "MEDYA"):
                    if hasattr(m, ad):
                        setattr(m, ad, getattr(ortak, ad))
        os.environ["SIRLAR"] = json.dumps({"IG_KAFE": "tok", "LLM_ANAHTAR": "x", "SPRITE_KEY": "y"})
        ortak.yaz(ortak.VERI / "hesaplar.json", {"hesaplar": [
            {"ad": "kafe", "konu": "Trabzon'da kafe", "saatler": ["09:00", "19:00"], "aktif": True}]})

    def tearDown(self):
        ortak.VERI, ortak.GONDERILER, ortak.MEDYA = self.eski
        shutil.rmtree(self.t)


class OrtakTest(GeciciVeri):
    def test_bos_saatler(self):
        an = dt.datetime(2026, 12, 1, 10, 0, tzinfo=ortak.TR)
        s = ortak.bos_saatler(ortak.hesaplar()[0], 1, an)
        self.assertEqual([z.isoformat()[:16] for z in s], ["2026-12-01T19:00", "2026-12-02T09:00", "2026-12-02T19:00"])
        ortak.gonderi_kaydet({"id": "a", "hesap": "kafe", "durum": "taslak", "zaman": "2026-12-01T19:00:00+03:00"})
        s = ortak.bos_saatler(ortak.hesaplar()[0], 1, an)
        self.assertEqual(len(s), 2)

    def test_sir_adi(self):
        self.assertEqual(ortak.sir_adi("kafe-2"), "IG_KAFE_2")


class LlmTest(unittest.TestCase):
    def test_json_ayikla(self):
        import llm
        self.assertEqual(llm.json_ayikla('<think>x</think>Tamam:\n```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(llm.json_ayikla('cevap [1, 2] bitti'), [1, 2])
        self.assertEqual(llm.model_sec(["text-embed", "llama-3", "deepseek-v4"]), "deepseek-v4")
        self.assertEqual(llm.model_sec(["deepseek-ocr-2", "dots-ocr", "glm-5.3", "deepseek-v4.1-flash"]), "deepseek-v4.1-flash")


def png(renk=(90, 120, 200)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (704, 1216), renk).save(b, "PNG")
    return b.getvalue()


class SahteLlm:
    def __init__(self, cevap):
        self.cevap = cevap

    def json_sor(self, *_a, **_k):
        return self.cevap


class SahteMotor:
    def ciz(self, *_a, **_k):
        return png()


class UretTest(GeciciVeri):
    def test_gorsel_ve_reels(self):
        import uret
        h = ortak.hesaplar()[0]
        llm = SahteLlm({"gonderiler": [
            {"fikir": "Sabah kahvesi", "metin": "Günaydın!", "etiketler": ["kahve", "#trabzon"], "ekran_yazisi": "Günaydın",
             "sahneler": [{"tarif": "coffee cup", "yazi": ""}]},
            {"fikir": "Simit", "metin": "Sıcak simit", "etiketler": [], "ekran_yazisi": "",
             "sahneler": [{"tarif": "a", "yazi": "Bir"}, {"tarif": "b", "yazi": "İki"}]}]})
        planlar = uret.planla(llm, h, ["gorsel", "reels"])
        z = ortak.simdi() + dt.timedelta(days=1)
        g1 = uret.uret_bir(SahteMotor(), h, planlar[0], z)
        g2 = uret.uret_bir(SahteMotor(), h, planlar[1], z)
        self.assertIn("#kahve #trabzon", g1["metin"])
        self.assertTrue((ortak.MEDYA.parent / g1["gorseller"][0]).exists())
        self.assertTrue((ortak.MEDYA.parent / g2["video"]).exists())
        self.assertEqual(len(ortak.gonderiler()), 2)


class SahteIg:
    """Instagram API taklidi: çağrıları kaydeder."""

    def __init__(self):
        self.cagrilar = []

    def __call__(self, yontem, url, govde):
        self.cagrilar.append((yontem, url, govde))
        if "assigned_instagram_accounts" in url:
            return {"data": [{"id": "999", "username": "kafe"}]}
        if url.endswith("/media") and yontem == "POST":
            return {"id": "kap1"}
        if "status_code" in url:
            return {"status_code": "FINISHED"}
        if url.endswith("media_publish"):
            return {"id": "m1"}
        if "permalink" in url and "/media?" not in url:
            return {"permalink": "https://instagram.com/p/x"}
        if "/media?" in url:
            return {"data": [{"id": "m1", "caption": "Sabah", "comments_count": 2, "permalink": "p"}]}
        if "/comments?" in url:
            return {"data": [{"id": "y1", "text": "Kaçta açıksınız?", "username": "ayse"},
                             {"id": "y2", "text": "Çok güzel", "username": "veli",
                              "replies": {"data": [{"id": "r", "username": "kafe"}]}}]}
        if url.endswith("/replies"):
            return {"id": "c1"}
        raise AssertionError(url)


class PaylasTest(GeciciVeri):
    def test_onayli_gonderi_paylasilir(self):
        import paylas
        g = {"id": "g1", "hesap": "kafe", "tur": "gorsel", "durum": "onayli", "metin": "Merhaba",
             "zaman": (ortak.simdi() - dt.timedelta(minutes=5)).isoformat(), "gorseller": ["medya/g1/1.jpg"]}
        h = ortak.hesaplar()[0]
        self.assertTrue(paylas.zamani_geldi_mi(g, h, ortak.simdi()))
        ig = SahteIg()
        mid, link = paylas.paylas(g, h, "https://site", ig, kontrol=lambda u: True)
        self.assertEqual(mid, "m1")
        self.assertEqual(ortak.hesaplar()[0]["ig_id"], "999")
        self.assertIn("image_url=https%3A%2F%2Fsite%2Fmedya%2Fg1%2F1.jpg", ig.cagrilar[1][2].decode())
        self.assertTrue(ig.cagrilar[1][1].startswith("https://graph.facebook.com/v27.0/999/media"))

    def test_taslak_otomatik_kapaliysa_paylasilmaz(self):
        import paylas
        g = {"durum": "taslak", "zaman": "2020-01-01T00:00:00+03:00"}
        self.assertFalse(paylas.zamani_geldi_mi(g, {"otomatik_paylas": False}, ortak.simdi()))
        self.assertTrue(paylas.zamani_geldi_mi(g, {"otomatik_paylas": True}, ortak.simdi()))


class YorumTest(GeciciVeri):
    def test_toplar_taslak_yazar_onayliyi_gonderir(self):
        import yorum
        yorum.DOSYA = ortak.VERI / "yorumlar.json"
        ig = SahteIg()
        llm = SahteLlm({"cevaplar": [{"no": 0, "cevap": "Her gün 08:00'de açığız!"}]})
        yorum.main(ig, llm)
        k = ortak.oku(yorum.DOSYA)
        self.assertEqual(k["y1"]["durum"], "bekliyor")
        self.assertEqual(k["y1"]["taslak"], "Her gün 08:00'de açığız!")
        self.assertEqual(k["y2"]["durum"], "gonderildi")  # zaten cevaplanmış
        k["y1"]["durum"] = "onayli"
        ortak.yaz(yorum.DOSYA, k)
        yorum.main(ig, llm)
        self.assertEqual(ortak.oku(yorum.DOSYA)["y1"]["durum"], "gonderildi")
        self.assertTrue(any(u.endswith("y1/replies") for _, u, _ in ig.cagrilar))



class ArastirTest(GeciciVeri):
    def test_strateji_ve_istem(self):
        import arastir
        arastir.KLASOR = ortak.VERI / "strateji"
        arastir.gundem = lambda adet=20: ["Kandil gecesi", "Maç sonucu"]
        arastir.arama_onerileri = lambda k: "Google 'tasavvuf': tasavvuf sözleri | tasavvuf nedir"

        class Ig(SahteIg):
            def __call__(self, yontem, url, govde):
                if "/media?" in url and "like_count" in url:
                    return {"data": [{"id": "1", "caption": "Sabır", "media_type": "IMAGE", "like_count": 50, "comments_count": 4},
                                     {"id": "2", "caption": "Sevgi", "media_type": "VIDEO", "like_count": 300, "comments_count": 20}]}
                if "ig_hashtag_search" in url:
                    return {"data": [{"id": "h1"}]}
                if "business_discovery" in url:
                    if "yokhesap" in url:
                        raise IgHata("HTTP 400: yok")
                    return {"business_discovery": {"followers_count": 120000, "media": {"data": [
                        {"caption": "Rakip gönderisi", "media_type": "VIDEO", "like_count": 45000, "comments_count": 900}]}}}
                if "top_media" in url:
                    return {"data": [{"caption": "Popüler söz", "media_type": "CAROUSEL_ALBUM", "like_count": 9000}]}
                return super().__call__(yontem, url, govde)
        from instagram import IgHata, Instagram
        ig = Instagram("t", istek=Ig())
        istemler = []

        class L:
            def json_sor(self, sistem, istem, *_a):
                if "anahtar kelime" in istem:
                    return {"kelimeler": ["tasavvuf"], "hesaplar": ["iyihesap", "yokhesap"]}
                istemler.append(istem)
                return {"ozet": "Reels öne çıkıyor", "temalar": ["sevgi"], "etiketler": {"genis": ["#sevgi"]}}
        k = arastir.strateji(L(), ortak.hesaplar()[0], ig=ig)
        self.assertIn("beğeni 300", istemler[0].split("EN İYİLER:")[1].splitlines()[1])
        self.assertIn("Popüler söz", istemler[0])
        self.assertIn("Kandil gecesi", istemler[0])
        self.assertIn("tasavvuf sözleri", istemler[0])
        self.assertIn("@iyihesap (120000 takipçi)", istemler[0])
        self.assertNotIn("yokhesap", istemler[0])
        self.assertIn("YOUTUBE_ANAHTAR yok", istemler[0])
        metin = arastir.istem_metni(k)
        self.assertIn("Reels öne çıkıyor", metin)
        self.assertIn("#sevgi", metin)
        arastir.strateji(L(), ortak.hesaplar()[0], ig=ig)  # 20 saat içinde yeniden araştırmaz
        self.assertEqual(len(istemler), 1)



class AyetTest(GeciciVeri):
    SAHTE = {"code": 200, "data": [
        {"text": "يَا أَيُّهَا الَّذِينَ آمَنُوا اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ", "edition": {"identifier": "quran-uthmani"},
         "surah": {"englishName": "Al-Baqara"}},
        {"text": "Ey iman edenler! Sabır ve namaz ile Allah'tan yardım isteyin. Şüphesiz Allah sabredenlerle beraberdir.",
         "edition": {"identifier": "tr.diyanet"}, "surah": {"englishName": "Al-Baqara"}}]}

    def test_getir_ve_parcala(self):
        import ayet
        a = ayet.getir("2:153", istek=lambda url: self.SAHTE)
        self.assertEqual(a["ref"], "2:153")
        self.assertIn("Diyanet", a["kaynak"])
        p = ayet.parcala(a["meal"], 3)
        self.assertEqual(" ".join(x for x in p if x), a["meal"])
        self.assertEqual(len(p), 3)
        with self.assertRaises(ayet.AyetHata):
            ayet.referans_coz("Bakara suresi")
        with self.assertRaises(ayet.AyetHata):
            ayet.getir("2:999", istek=lambda url: {"code": 404, "data": "yok"})

    def test_reels_meali_birebir_kullanir(self):
        import ayet
        import uret
        uret.ayet_getir = lambda ref: ayet.getir(ref, istek=lambda url: self.SAHTE)
        plan = {"tur": "reels", "fikir": "Sabır", "metin": "Sabır üzerine.", "etiketler": [], "ayet": "2:153",
                "sahneler": [{"tarif": "a", "yazi": "UYDURMA"}, {"tarif": "b", "yazi": "UYDURMA"}]}
        g = uret.uret_bir(SahteMotor(), ortak.hesaplar()[0], plan, None)
        self.assertTrue(g["metin"].startswith("“Ey iman edenler!"))
        self.assertIn("Diyanet İşleri meali", g["metin"])
        self.assertNotIn("UYDURMA", json.dumps(plan, ensure_ascii=False))

    def test_dogrulanamayan_ayet_uretilmez(self):
        import ayet
        import uret

        def hata(ref):
            raise ayet.AyetHata("yok")
        uret.ayet_getir = hata
        with self.assertRaises(SystemExit):
            uret.uret_bir(SahteMotor(), ortak.hesaplar()[0], {"tur": "gorsel", "ayet": "2:153", "sahneler": [{"tarif": "a"}]}, None)



class KutuphaneTest(GeciciVeri):
    def test_kutuphaneden_secer_ve_keser(self):
        import muzik
        kaynak = self.t / "kaynak.wav"
        muzik.besteleyici("sakin", 40, kaynak, 1)
        os.environ["SIRLAR"] = json.dumps({"GH_PAT": "x"})

        def sahte(yol, pat, ham=False):
            if ham:
                return kaynak.read_bytes()
            return [{"type": "file", "name": "ney1.wav", "path": "kutuphane/ney1.wav"},
                    {"type": "file", "name": "notlar.txt", "path": "kutuphane/notlar.txt"}]
        eski, muzik._gh = muzik._gh, sahte
        try:
            yol, ad = muzik.kutuphaneden(12, self.t / "m.mp3", seed=3)
            self.assertEqual(ad, "ney1.wav")
            import subprocess
            sure = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(yol)],
                                        capture_output=True, text=True).stdout)
            self.assertAlmostEqual(sure, 12, delta=0.3)
            y, k = muzik.muzik_hazirla("", "sakin", 10, self.t / "n.mp3", 1, {"ad": "kafe"})
            self.assertTrue(k.startswith("Müzik kütüphanesi"))
            y, k = muzik.muzik_hazirla("", "sakin", 10, self.t / "o.mp3", 1, {"ad": "kafe", "kutuphane": False})
            self.assertTrue(k.startswith("kod bestesi"))
        finally:
            muzik._gh = eski



class EtiketTest(unittest.TestCase):
    def test_her_bicim_temiz_listeye(self):
        import uret
        self.assertEqual(uret.etiketleri_duzenle("#tövbe #rahmet"), ["#tövbe", "#rahmet"])
        self.assertEqual(uret.etiketleri_duzenle("tövbe, iç huzur"), ["#tövbe", "#içhuzur"])
        self.assertEqual(uret.etiketleri_duzenle(["#İman", "#iman", "Sabır"]), ["#iman", "#sabır"])
        self.assertTrue(uret.etiketli_metin("x", "#tövbe").endswith("\n\n#tövbe"))

    def test_turkce_sure_adi(self):
        import ayet
        self.assertEqual(ayet.SURE_ADLARI_TR[25], "Furkan")
        self.assertEqual(len(ayet.SURE_ADLARI_TR), 114)


if __name__ == "__main__":
    unittest.main()

