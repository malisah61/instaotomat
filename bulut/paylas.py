"""Zamanı gelen onaylı gönderileri Instagram'a paylaşır.

Onaylı (durum=onayli) — ya da hesapta "otomatik_paylas" açıksa taslak — ve zamanı geçmiş gönderiler paylaşılır.
python3 bulut/paylas.py [--id GONDERI_ID]   (--id: zamanı beklemeden hemen paylaş)
"""
import argparse
import shutil
import urllib.request

from instagram import IgHata, Instagram
from ortak import MEDYA, ayar, gonderi_kaydet, gonderiler, hesap_kaydet, hesaplar, ozet_yaz, simdi, token, zaman_oku


def erisilebilir(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return r.status == 200
    except Exception:  # noqa
        return False


def ig_id(ig, hesap):
    if not hesap.get("ig_id"):
        ben = ig.ben()
        hedef = (hesap.get("kullanici") or "").lstrip("@").lower()
        for h in ben.get("hepsi", [ben]):  # bir token birden çok hesabı kapsayabilir
            if hedef and (h.get("username") or "").lower() == hedef:
                ben = h
        hesap["ig_id"] = ben["id"]
        hesap["kullanici"] = hesap.get("kullanici") or "@" + ben.get("username", "")
        hesap_kaydet(hesap)
    return hesap["ig_id"]


def istemci(hesap, tok, istek=None):
    a = ayar()
    if hesap.get("giris") == "instagram":
        return Instagram(tok, a.get("ig_surum_eski", "v23.0"), istek, "instagram")
    return Instagram(tok, a["ig_surum"], istek, "unified")


def paylas(g, hesap, site, istek=None, kontrol=erisilebilir):
    tok = token(hesap)
    if not tok:
        raise IgHata(f"{hesap['ad']} hesabının Instagram token'ı yok (Hesaplar > Token)")
    ig = istemci(hesap, tok, istek)
    hid = ig_id(ig, hesap)
    urller = [f"{site}/{p}" for p in g.get("gorseller", [])]
    video = f"{site}/{g['video']}" if g.get("video") else ""
    for u in urller + ([video] if video else []):
        if not kontrol(u):
            raise BekleHata(f"medya henüz yayında değil: {u}")
    if g["tur"] == "reels":
        mid = ig.reels_paylas(hid, video, g["metin"], urller[0] if urller else None)
    elif g["tur"] == "carousel" and len(urller) > 1:
        mid = ig.carousel_paylas(hid, urller, g["metin"])
    else:
        mid = ig.gorsel_paylas(hid, urller[0], g["metin"])
    return mid, ig.kalici_link(mid)


class BekleHata(Exception):
    """Geçici durum: bir sonraki çalıştırmada yeniden denenir."""


def zamani_geldi_mi(g, hesap, an):
    if g.get("durum") == "onayli":
        pass
    elif g.get("durum") == "taslak" and hesap.get("otomatik_paylas"):
        pass
    else:
        return False
    z = zaman_oku(g.get("zaman"))
    return z is not None and z <= an


def eski_medyayi_temizle(gun=45):
    """Paylaşılalı 45 günü geçen gönderilerin medyasını sil (repo şişmesin); kayıt kalır."""
    sinir = simdi().timestamp() - gun * 86400
    for g in gonderiler():
        z = zaman_oku(g.get("paylasim_zamani"))
        if g.get("durum") == "paylasildi" and z and z.timestamp() < sinir and (MEDYA / g["id"]).exists():
            shutil.rmtree(MEDYA / g["id"])
            g["medya_silindi"] = True
            gonderi_kaydet(g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="")
    a = ap.parse_args()
    site = ayar()["site_url"].rstrip("/")
    hes = {h["ad"]: h for h in hesaplar()}
    an = simdi()
    sayi = 0
    for g in gonderiler():
        h = hes.get(g.get("hesap"))
        if not h:
            continue
        if a.id:
            if g["id"] != a.id or g.get("durum") == "paylasildi":
                continue
        elif not zamani_geldi_mi(g, h, an):
            continue
        try:
            mid, link = paylas(g, h, site)
            g.update(durum="paylasildi", ig_medya_id=mid, link=link, paylasim_zamani=simdi().isoformat(), hata="")
            ozet_yaz(f"Paylaşıldı: **{h['ad']}** · {g['tur']} · {g.get('fikir', '')} {link}")
            sayi += 1
        except BekleHata as e:
            ozet_yaz(f"Bekliyor: {g['id']} — {e}")
            continue
        except IgHata as e:
            g["deneme"] = g.get("deneme", 0) + 1
            g["hata"] = str(e)
            if g["deneme"] >= 3:
                g["durum"] = "hata"
            ozet_yaz(f"HATA: {g['id']} — {e}")
        gonderi_kaydet(g)
    eski_medyayi_temizle()
    ozet_yaz(f"{sayi} gönderi paylaşıldı.")


if __name__ == "__main__":
    main()
