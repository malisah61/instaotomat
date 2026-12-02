"""İçerik üretir: fikir + metin + etiketler (LLM) → görseller (Sprite Atölye) → gönderi / Reels taslağı.

python3 bulut/uret.py [--hesap AD] [--adet N] [--konu "..."] [--tur gorsel|carousel|reels|karisik]
Adet verilmezse hesabın önümüzdeki 3 gündeki boş paylaşım saatleri doldurulur.
"""
import argparse
import random
import re
from pathlib import Path

from llm import Llm
from medya import gonderi_gorseli, reels_videosu, sahne_sureleri
from ayet import AyetHata, getir as ayet_getir, parcala
from muzik import muzik_hazirla
from motor import Motor
from ortak import (MEDYA, bos_saatler, gonderi_kaydet, gonderiler, hesaplar, ozet_yaz, simdi, yeni_id)

SISTEM = """Sen Türkiye'de milyonlarca etkileşim almış içerikler üretmiş bir Instagram içerik direktörüsün.
Yazarken: ilk satır kaydırmayı durduran bir kanca olur; metin akıcı, samimi, doğal Türkçedir; kaydetme ve paylaşma
isteği uyandırır; sonda yorum yazdıracak bir soru ya da çağrı vardır. Klişe, yapay ve abartılı ifadelerden kaçınırsın;
emoji ölçülü kullanırsın. Görsel tarifi yazarken Stable Diffusion XL için profesyonel istem (prompt) yazarsın.
Sadece istenen JSON'u verirsin, başka hiçbir şey yazmazsın."""

ISTEM = """Hesap: {kullanici}
Hesabın konusu: {konu}
Hedef kitle: {hedef}
Ses tonu: {ton}
Görsel tarzı: {stil_aciklama}
{ozel_konu}

GÜNCEL ARAŞTIRMA VE STRATEJİ (buna göre üret):
{strateji}

Son paylaşılan/planlanan fikirler (bunları TEKRARLAMA, açıyı da değiştir):
{onceki}

{adet} yeni gönderi planla. Türler sırasıyla: {turler}

Her gönderi için şu alanlar:
- "tur": verilen tür ("gorsel", "carousel" ya da "reels")
- "fikir": tek cümlelik özet (Türkçe)
- "metin": Instagram açıklaması (Türkçe). İlk satır güçlü kanca; 2-5 kısa paragraf; boş satırlarla okunaklı;
  sonda yorum çağrısı ya da soru; uygunsa "kaydet / paylaş" çağrısı. Etiketleri buraya YAZMA.
- "etiketler": JSON LİSTESİ olarak 10-15 hashtag, ör. ["#tövbe", "#rahmet", "#tasavvuf"] — 3 geniş + 5-6 orta + 5-6 niş;
  Türkiye'de gerçekten kullanılan, boşluksuz, doğal etiketler
- "ekran_yazisi": görselin üstüne en fazla 8 kelimelik çarpıcı Türkçe başlık (alıntı/söz ise kısa hali; gerekmiyorsa "")
- "ayet": Kur'an ayeti kullanılacaksa YALNIZCA referans: "sure:ayet" (ör. "2:153"); kullanılmayacaksa "".
  AYET METNİNİ VE MEALİNİ ASLA KENDİN YAZMA — sistem doğrulanmış kaynaktan (Diyanet meali) ekler.
  Reels için kısa ayetler seç (meali ~35 kelimeyi geçmesin). Açıklamada ve ekran yazılarında ayet/meal yazma;
  açıklamayı ayetin mesajı üzerine kendi cümlelerinle, saygılı bir dille yaz.
- "muzik": (yalnızca reels) arka plan müziği için İNGİLİZCE kısa tarif: tür, enstrümanlar, ruh hâli, tempo
  (ör. "warm lo-fi piano with soft strings, peaceful, 70 bpm"); sözsüz (instrumental). İçeriğin duygusuna uysun.
- "muzik_ruh": (yalnızca reels) şunlardan biri: sakin, duygusal, umutlu, enerjik, gizemli, huzur, tasavvuf
  {muzik_kurali}
- "sahneler": gorsel: 1, carousel: 3-5, reels: 5-7 sahne (video ~30 saniye; birbirini takip eden, hikâye kuran görüntüler). Reels'te 1. sahnenin yazısı merak uyandıran kanca olsun.
  Her sahne: {{"tarif": "İNGİLİZCE SDXL istemi", "yazi": "en fazla 7 kelimelik Türkçe ekran yazısı (carousel ve reels için)"}}
  SDXL istemi kuralları: virgülle ayrılmış, ayrıntılı: ana konu, ortam, ışık (golden hour, soft window light vb.),
  kompozisyon (rule of thirds, close-up, wide shot), renk paleti, atmosfer, kamera/lens ya da sanat tarzı, kalite
  kelimeleri (highly detailed, sharp focus). Görselde yazı/harf OLMASIN. {insan_kurali}

Cevap biçimi: {{"gonderiler": [ ... ]}}"""

INSAN_YOK = ("İNSAN YÜZÜ VE TANINABİLİR KİŞİ OLMASIN: manzara, doğa, nesneler, mekânlar, eller, arkadan siluet "
             "(yüz görünmeden) kullan; gerçek kişilere benzeyen hiçbir şey çizme.")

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


def planla(llm, hesap, turler, konu="", strateji_metni=""):
    onceki = [g.get("fikir", "") for g in gonderiler(hesap["ad"])][-20:]
    stil = hesap.get("stil", "other")
    istem = ISTEM.format(
        kullanici=hesap.get("kullanici") or hesap["ad"], konu=hesap.get("konu", ""),
        hedef=hesap.get("hedef", "genel"), ton=hesap.get("ton", "samimi"),
        stil_aciklama=STIL.get(stil, stil),
        ozel_konu=f"Bu seferki özel konu/kampanya: {konu}" if konu else "",
        onceki="\n".join(f"- {f}" for f in onceki if f) or "(yok)",
        adet=len(turler), turler=", ".join(turler),
        strateji=strateji_metni or "(araştırma verisi yok — sektör bilgini kullan)",
        insan_kurali=INSAN_YOK if hesap.get("insan_yok", True) else "",
        muzik_kurali=(f"Hesabın müzik tarzı ZORUNLU: {hesap['muzik_tarzi']} — müzik tarifini bu tarzda yaz."
                      if hesap.get("muzik_tarzi") else ""))
    d = llm.json_sor(SISTEM, istem)
    liste = d.get("gonderiler", d) if isinstance(d, dict) else d
    if not isinstance(liste, list) or not liste:
        raise SystemExit("model gönderi listesi vermedi")
    for i, g in enumerate(liste[:len(turler)]):
        g["tur"] = turler[i]
    return liste[:len(turler)]


TASAVVUF_MUZIK = ("Mevlevi Sufi ney taksim, solo Turkish ney (end-blown reed flute) in the foreground playing slow "
                  "breathy improvised melody, makam Hicaz, Ottoman classical Sufi music, sparse soft bendir frame drum, "
                  "low drone, deep reverb, meditative, spiritual, sacred, slow tempo, no piano, no strings, instrumental")


def muzik_tarifi(hesap, plan):
    """Hesabın müzik tarzı tasavvuf/ney ise ACE-Step tarifinin başına sabit tasavvuf tarifi eklenir."""
    tarz = (hesap.get("muzik_tarzi") or "").lower()
    tarif, ruh = plan.get("muzik", ""), plan.get("muzik_ruh", "sakin")
    if any(k in tarz for k in ("ney", "tasavvuf", "sufi", "mevlevi", "ilahi")):
        return TASAVVUF_MUZIK, "tasavvuf"  # model tarifi piyano vb. getirip ney'i bastırmasın
    if tarz and tarz not in tarif.lower():
        tarif = f"{tarz}, {tarif}".strip(", ")
    return tarif, ruh


def etiketleri_duzenle(etiketler, en_fazla=15):
    """Model etiketleri liste, virgüllü ya da boşluklu metin verebilir; hepsini temiz #etiket listesine çevirir."""
    def bol(metin):
        # "#a #b" → a, b ; "a, b" → a, b ; "iç huzur" (tek etiket) → içhuzur
        if "#" in metin:
            return [p for p in metin.split("#") if p.strip()]
        if re.search(r"[,;]", metin):
            return re.split(r"[,;]", metin)
        return [metin]

    if isinstance(etiketler, str):
        etiketler = bol(etiketler)
    temiz, gorulen = [], set()
    for e in etiketler or []:
        if not isinstance(e, str):
            continue
        for parca in bol(e):
            # Türkçe harfler dahil yalnızca harf/rakam/_ kalsın; büyük İ/I doğru küçülsün
            et = re.sub(r"[^\w]", "", parca.replace("İ", "i").replace("I", "ı").lower())
            if len(et) >= 2 and not et.isdigit() and et not in gorulen:
                gorulen.add(et)
                temiz.append("#" + et)
    return temiz[:en_fazla]


def etiketli_metin(metin, etiketler):
    etiketler = etiketleri_duzenle(etiketler)
    return (metin.strip() + ("\n\n" + " ".join(etiketler) if etiketler else "")).strip()


def uret_bir(motor, hesap, plan, zaman):
    gid = yeni_id(hesap["ad"])
    klasor = MEDYA / gid
    klasor.mkdir(parents=True, exist_ok=True)
    stil = hesap.get("stil", "other")
    ek = TARIF_EKI.get(stil, "")
    sahneler = plan.get("sahneler") or [{"tarif": plan.get("fikir", ""), "yazi": ""}]
    ayet = None
    if plan.get("ayet"):
        try:
            ayet = ayet_getir(plan["ayet"])
        except AyetHata as e:
            raise SystemExit(f"ayet doğrulanamadı, gönderi üretilmedi: {e}") from None
    tur = plan["tur"]
    if tur == "gorsel":
        sahneler = sahneler[:1]
    else:
        sahneler = sahneler[:7 if tur == "reels" else 5]
    seed = random.randint(1, 2**30)
    g = {"id": gid, "hesap": hesap["ad"], "tur": tur, "durum": "taslak", "olusturma": simdi().isoformat(),
         "zaman": zaman.isoformat() if zaman else "", "fikir": plan.get("fikir", ""),
         "metin": etiketli_metin(plan.get("metin", ""), plan.get("etiketler")), "gorseller": [], "video": ""}
    if ayet:
        # Meal ekranda sahnelere bölünür; açıklamanın başına meal + Arapça + kaynak birebir eklenir
        g["ayet"] = ayet
        g["metin"] = (f"“{ayet['meal']}”\n({ayet['kaynak']})\n\n{ayet['arapca']}\n\n" + g["metin"]).strip()
        if tur == "gorsel":
            plan["ekran_yazisi"] = ayet["meal"] if len(ayet["meal"].split()) <= 30 else ""
        else:
            for s_, yazi in zip(sahneler, parcala(ayet["meal"], len(sahneler))):
                s_["yazi"] = yazi
            if tur == "reels":
                sahneler[-1]["yazi"] = (sahneler[-1].get("yazi", "") + f" ({ayet['sure_adi']} {ayet['ayet']})").strip()
    if tur == "reels":
        kareler = []
        for i, s in enumerate(sahneler):
            png = motor.ciz(s["tarif"] + ek, 704, 1216, stil, seed + i, insan_yok=hesap.get("insan_yok", True))
            kareler.append((png, s.get("yazi", "")))
        sureler = sahne_sureleri([y for _, y in kareler], float(hesap.get("reels_sure", 30)))
        sure = sum(sureler) - (len(kareler) - 1) * 0.5
        tarif, ruh = muzik_tarifi(hesap, plan)
        muzik_yolu, kaynak = muzik_hazirla(tarif, ruh, sure, klasor / "muzik.mp3", seed, hesap)
        g["muzik"] = {"kaynak": kaynak, "tarif": "" if kaynak.startswith("Müzik kütüphanesi") else tarif, "ruh": ruh}
        if kaynak.startswith("Müzik kütüphanesi: "):
            g["muzik"]["dosya"] = kaynak.split(": ", 1)[1]
        video = reels_videosu(kareler, klasor / "reels.mp4", muzik=muzik_yolu, sureler=sureler)
        Path(muzik_yolu).unlink(missing_ok=True)  # müzik videonun içinde; ayrı dosya repoyu şişirmesin
        kapak = gonderi_gorseli(kareler[0][0], plan.get("ekran_yazisi", ""), (1080, 1920))
        (klasor / "kapak.jpg").write_bytes(kapak)
        g["video"] = str(video.relative_to(MEDYA.parent))
        g["gorseller"] = [f"medya/{gid}/kapak.jpg"]
    else:
        for i, s in enumerate(sahneler):
            png = motor.ciz(s["tarif"] + ek, 896, 1152, stil, seed + i, insan_yok=hesap.get("insan_yok", True))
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
        try:
            from arastir import istem_metni, strateji
            strateji_metni = istem_metni(strateji(llm, h))
            ozet_yaz(f"**{h['ad']}** stratejisi güncel.")
        except (Exception, SystemExit) as e:  # noqa — araştırma olmadan da üret
            strateji_metni = ""
            ozet_yaz(f"**{h['ad']}** araştırma atlandı: {str(e)[:200]}")
        planlar = planla(llm, h, tur_listesi(h, adet, a.tur), a.konu, strateji_metni)
        for i, plan in enumerate(planlar):
            zaman = saatler[i] if i < len(saatler) else None
            try:
                g = uret_bir(motor, h, plan, zaman)
                ozet_yaz(f"**{h['ad']}** · {g['tur']} · {g['zaman'][:16] or 'zamansız'} — {g['fikir']}")
            except SystemExit as e:
                ozet_yaz(f"**{h['ad']}** · üretim başarısız: {e}")


if __name__ == "__main__":
    main()
