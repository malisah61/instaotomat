"""İçerik üretir: fikir + metin + etiketler (LLM) → görseller (Sprite Atölye) → gönderi / Reels taslağı.

python3 bulut/uret.py [--hesap AD] [--adet N] [--konu "..."] [--tur gorsel|carousel|reels|karisik]
Adet verilmezse hesabın önümüzdeki 3 gündeki boş paylaşım saatleri doldurulur.
"""
import argparse
import random

from llm import Llm
from medya import gonderi_gorseli, reels_videosu
from motor import Motor
from ortak import (MEDYA, bos_saatler, gonderi_kaydet, gonderiler, hesaplar, ozet_yaz, simdi, yeni_id)

SISTEM = """Sen deneyimli bir Türk sosyal medya içerik üreticisisin. Instagram için özgün, akıcı, doğal Türkçe yazarsın.
Klişe ve yapay ifadelerden kaçınırsın; emoji ölçülü kullanırsın. Sadece istenen JSON'u verirsin, başka hiçbir şey yazmazsın."""

ISTEM = """Hesap: {kullanici}
Hesabın konusu: {konu}
Hedef kitle: {hedef}
Ses tonu: {ton}
Görsel tarzı: {stil_aciklama}
{ozel_konu}
Son paylaşılan/planlanan fikirler (bunları TEKRARLAMA):
{onceki}

{adet} yeni gönderi planla. Türler sırasıyla: {turler}

Her gönderi için şu alanlar:
- "tur": verilen tür ("gorsel", "carousel" ya da "reels")
- "fikir": tek cümlelik özet (Türkçe)
- "metin": Instagram açıklaması (Türkçe, 2-5 kısa paragraf, sonunda bir soru ya da çağrı; etiketleri buraya YAZMA)
- "etiketler": 8-15 ilgili hashtag, # işaretiyle, Türkçe ağırlıklı
- "ekran_yazisi": görselin üstüne yazılacak en fazla 8 kelimelik çarpıcı Türkçe başlık (gerekmiyorsa "")
- "sahneler": görsel tarifleri listesi. gorsel: 1 sahne, carousel: 3-5 sahne, reels: 3-5 sahne.
  Her sahne: {{"tarif": "İNGİLİZCE ayrıntılı görsel tarifi (konu, ortam, ışık, kompozisyon, renkler; görselde yazı OLMASIN)", "yazi": "o sahnenin üstüne yazılacak en fazla 7 kelimelik Türkçe yazı (carousel ve reels için)"}}

Cevap biçimi: {{"gonderiler": [ ... ]}}"""

STIL = {
    "other": "gerçekçi, profesyonel fotoğraf gibi",
    "cartoon": "renkli çizgi film illüstrasyonu",
    "dark": "karanlık fantastik, dramatik",
    "chibi": "sevimli büyük başlı karakterler",
    "pixel": "pixel art",
}
TARIF_EKI = {
    "other": ", professional photography, natural light, high detail, instagram aesthetic, sharp focus",
    "cartoon": ", vibrant cartoon illustration, clean lines, high detail",
    "dark": ", dark fantasy art, dramatic lighting, high detail",
    "chibi": ", cute chibi style, colorful, high detail",
    "pixel": ", pixel art, detailed",
}


def tur_listesi(hesap, adet, tur):
    if tur and tur != "karisik":
        return [tur] * adet
    oran = float(hesap.get("reels_orani", 0.3))
    car = float(hesap.get("carousel_orani", 0.2))
    out = []
    for _ in range(adet):
        r = random.random()
        out.append("reels" if r < oran else "carousel" if r < oran + car else "gorsel")
    return out


def planla(llm, hesap, turler, konu=""):
    onceki = [g.get("fikir", "") for g in gonderiler(hesap["ad"])][-20:]
    stil = hesap.get("stil", "other")
    istem = ISTEM.format(
        kullanici=hesap.get("kullanici") or hesap["ad"], konu=hesap.get("konu", ""),
        hedef=hesap.get("hedef", "genel"), ton=hesap.get("ton", "samimi"),
        stil_aciklama=STIL.get(stil, stil),
        ozel_konu=f"Bu seferki özel konu/kampanya: {konu}" if konu else "",
        onceki="\n".join(f"- {f}" for f in onceki if f) or "(yok)",
        adet=len(turler), turler=", ".join(turler))
    d = llm.json_sor(SISTEM, istem)
    liste = d.get("gonderiler", d) if isinstance(d, dict) else d
    if not isinstance(liste, list) or not liste:
        raise SystemExit("model gönderi listesi vermedi")
    for i, g in enumerate(liste[:len(turler)]):
        g["tur"] = turler[i]
    return liste[:len(turler)]


def etiketli_metin(metin, etiketler):
    etiketler = [e if e.startswith("#") else f"#{e}" for e in (etiketler or []) if e]
    return (metin.strip() + ("\n\n" + " ".join(etiketler[:30]) if etiketler else "")).strip()


def uret_bir(motor, hesap, plan, zaman):
    gid = yeni_id(hesap["ad"])
    klasor = MEDYA / gid
    klasor.mkdir(parents=True, exist_ok=True)
    stil = hesap.get("stil", "other")
    ek = TARIF_EKI.get(stil, "")
    sahneler = plan.get("sahneler") or [{"tarif": plan.get("fikir", ""), "yazi": ""}]
    tur = plan["tur"]
    if tur == "gorsel":
        sahneler = sahneler[:1]
    else:
        sahneler = sahneler[:5]
    seed = random.randint(1, 2**30)
    g = {"id": gid, "hesap": hesap["ad"], "tur": tur, "durum": "taslak", "olusturma": simdi().isoformat(),
         "zaman": zaman.isoformat() if zaman else "", "fikir": plan.get("fikir", ""),
         "metin": etiketli_metin(plan.get("metin", ""), plan.get("etiketler")), "gorseller": [], "video": ""}
    if tur == "reels":
        kareler = []
        for i, s in enumerate(sahneler):
            png = motor.ciz(s["tarif"] + ek, 704, 1216, stil, seed + i)
            kareler.append((png, s.get("yazi", "")))
        video = reels_videosu(kareler, klasor / "reels.mp4")
        kapak = gonderi_gorseli(kareler[0][0], plan.get("ekran_yazisi", ""), (1080, 1920))
        (klasor / "kapak.jpg").write_bytes(kapak)
        g["video"] = str(video.relative_to(MEDYA.parent))
        g["gorseller"] = [f"medya/{gid}/kapak.jpg"]
    else:
        for i, s in enumerate(sahneler):
            png = motor.ciz(s["tarif"] + ek, 896, 1152, stil, seed + i)
            yazi = plan.get("ekran_yazisi", "") if (tur == "gorsel" or i == 0) else s.get("yazi", "")
            (klasor / f"{i + 1}.jpg").write_bytes(gonderi_gorseli(png, yazi))
            g["gorseller"].append(f"medya/{gid}/{i + 1}.jpg")
    gonderi_kaydet(g)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hesap", default="")
    ap.add_argument("--adet", type=int, default=0)
    ap.add_argument("--konu", default="")
    ap.add_argument("--tur", default="karisik")
    a = ap.parse_args()

    liste = hesaplar(a.hesap)
    if not liste:
        ozet_yaz("Üretilecek hesap yok — uygulamada Hesaplar sekmesinden hesap ekle.")
        return
    llm, motor = Llm(), Motor()
    for h in liste:
        saatler = bos_saatler(h, int(h.get("plan_gun", 3)))
        adet = a.adet or min(len(saatler), 6)
        if adet <= 0:
            ozet_yaz(f"**{h['ad']}**: önümüzdeki günler zaten dolu.")
            continue
        planlar = planla(llm, h, tur_listesi(h, adet, a.tur), a.konu)
        for i, plan in enumerate(planlar):
            zaman = saatler[i] if i < len(saatler) else None
            try:
                g = uret_bir(motor, h, plan, zaman)
                ozet_yaz(f"**{h['ad']}** · {g['tur']} · {g['zaman'][:16] or 'zamansız'} — {g['fikir']}")
            except SystemExit as e:
                ozet_yaz(f"**{h['ad']}** · üretim başarısız: {e}")


if __name__ == "__main__":
    main()
