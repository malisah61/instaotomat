"""'Instagram ile bağlan': Meta girişinden dönen kodu token'a çevirir ve GitHub secret'ı (IG_<AD>) olarak yazar.

Secret yazmak için GH_PAT secret'ı (repo yetkili GitHub token'ı) gerekir; token repoya hiç yazılmaz.

python3 bulut/baglan.py --hesap AD --kod KOD
Kod tek kullanımlıktır ve birkaç dakikada geçersizleşir; çevirmek için uygulama sırrı gerekir.
"""
import argparse
import json
import urllib.error
import urllib.parse
import urllib.request

from instagram import Instagram, IgHata
from jeton import secret_yaz
import os

from ortak import VERI, ayar, hesap_kaydet, hesaplar, oku, ozet_yaz, simdi, sir_adi, sirlar, yaz


def meta_uygulama():
    """META_UYGULAMA: uygulama sırrı (App secret) — tek başına ya da "uygulama_id|sır" biçiminde.

    Dikkat: Graph API Explorer'daki "App Token" (id|…) sır değildir; Meta "Error validating client secret" der.
    Sır: Meta → App settings → Basic → App secret → Show.
    """
    deger = sirlar().get("META_UYGULAMA", "").strip()
    if not deger:
        return "", ""
    if "|" in deger:
        uid, sir = deger.split("|", 1)
        return uid.strip(), sir.strip()
    return str(ayar().get("meta_app_id", "")), deger


def kodu_cevir(kod, uid, sir, yonlendirme, surum):
    q = urllib.parse.urlencode({"client_id": uid, "client_secret": sir, "redirect_uri": yonlendirme, "code": kod})
    try:
        with urllib.request.urlopen(f"https://graph.facebook.com/{surum}/oauth/access_token?{q}", timeout=60) as r:
            return json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        metin = e.read().decode("utf-8", "replace")
        if "client secret" in metin.lower():
            raise SystemExit("META_UYGULAMA yanlış: uygulama sırrı (App secret) olmalı. Meta → App settings → Basic → "
                             "App secret → Show ile kopyalayıp secret'ı güncelle, sonra tekrar bağlan.") from None
        raise SystemExit(f"Kod token'a çevrilemedi (HTTP {e.code}): {metin[:400]}\n"
                         "Kodun süresi dolmuş olabilir — uygulamada tekrar 'Instagram ile bağlan'a bas.") from None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hesap", required=True)
    ap.add_argument("--kod", required=True)
    a = ap.parse_args()
    if not a.hesap.strip() or not a.kod.strip():
        raise SystemExit("hesap ve kod gerekli")
    liste = hesaplar(a.hesap)
    if not liste:
        raise SystemExit(f"'{a.hesap}' adlı hesap yok")
    hesap = liste[0]
    pat = sirlar().get("GH_PAT", "")
    if not pat:
        raise SystemExit("GH_PAT secret'ı yok — uygulamaya girerken kullandığın GitHub token'ını bu adla ekle.")
    uid, sir = meta_uygulama()
    if not sir:
        raise SystemExit("META_UYGULAMA secret'ı yok — Meta → App settings → Basic → App secret değerini bu adla ekle.")
    ay = ayar()
    tok = kodu_cevir(a.kod.strip(), uid, sir, ay["site_url"].rstrip("/") + "/", ay["ig_surum"])

    ig = Instagram(tok, ay["ig_surum"], giris="unified")
    try:
        ben = ig.ben()
    except IgHata as e:
        raise SystemExit(f"Token alındı ama Instagram hesabı görünmüyor: {e}") from None
    hedef = (hesap.get("kullanici") or "").lstrip("@").lower()
    secilen = next((h for h in ben.get("hepsi", [ben]) if (h.get("username") or "").lower() == hedef), ben)
    hesap["ig_id"] = secilen["id"]
    if secilen.get("username"):
        hesap["kullanici"] = "@" + secilen["username"]
    hesap.pop("giris", None)
    try:
        secret_yaz(sir_adi(hesap["ad"]), tok, pat, os.environ.get("GITHUB_REPOSITORY", "malisah61/instaotomat"))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Instagram token'ı alındı ama GitHub secret'ına yazılamadı (HTTP {e.code}). GH_PAT token'ının "
                         "'repo' izni olmalı (uygulamadaki hazır bağlantıyla oluşturulan token). Sonra tekrar bağlan.") from None
    hesap_kaydet(hesap)

    durum = oku(VERI / "token_durumu.json", {}) or {}
    durum[hesap["ad"]] = {"durum": "tamam", "not": "Instagram ile bağlandı (süresiz)", "zaman": simdi().isoformat()}
    yaz(VERI / "token_durumu.json", durum)
    ozet_yaz(f"**{hesap['ad']}** bağlandı: {hesap['kullanici']} ({hesap['ig_id']})")


if __name__ == "__main__":
    import sys
    try:
        main()
    except Exception as e:  # noqa — beklenmeyen hata da uygulamada görünsün
        import traceback
        traceback.print_exc()
        e = SystemExit(f"Beklenmeyen hata: {type(e).__name__}: {str(e)[:300]}")
        hesap = next((sys.argv[i + 1] for i, x in enumerate(sys.argv[:-1]) if x == "--hesap"), "")
        if hesap:
            d = oku(VERI / "token_durumu.json", {}) or {}
            d[hesap] = {"durum": "hata", "hata": str(e.code), "zaman": simdi().isoformat()}
            yaz(VERI / "token_durumu.json", d)
        raise e from None
    except SystemExit as e:
        if e.code not in (None, 0):  # hatayı uygulamada göstermek için kaydet (token içermez)
            hesap = next((sys.argv[i + 1] for i, x in enumerate(sys.argv[:-1]) if x == "--hesap"), "")
            if hesap:
                d = oku(VERI / "token_durumu.json", {}) or {}
                d[hesap] = {"durum": "hata", "hata": str(e.code)[:400], "zaman": simdi().isoformat()}
                yaz(VERI / "token_durumu.json", d)
            ozet_yaz(f"HATA: {e.code}")
        raise
