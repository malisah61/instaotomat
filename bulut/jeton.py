"""Instagram token'larının süresini uzatır (haftada bir). Yalnızca eski Instagram Login hesapları için;
Unified Login token'ları süresizdir.

Uzun ömürlü token 60 gün geçerli; yenilenince süre baştan başlar. Meta yeni bir token dizesi verirse
GH_PAT secret'ı tanımlıysa (Secrets: Read and write izinli) GitHub secret'ı güncellenir; değilse uyarı yazılır
ve uygulamada hesap kartında "token'ı yenile" uyarısı görünür.
"""
import base64
import json
import os
import urllib.request

from instagram import IgHata, yenile
from ortak import VERI, hesaplar, oku, ozet_yaz, simdi, sir_adi, sirlar, yaz


def secret_yaz(ad, deger, pat, repo):
    from nacl import encoding, public  # Actions'ta pip install pynacl

    def api(yontem, yol, govde=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{yol}", method=yontem,
                                     data=json.dumps(govde).encode() if govde else None,
                                     headers={"Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")

    anahtar = api("GET", "actions/secrets/public-key")
    kutu = public.SealedBox(public.PublicKey(anahtar["key"].encode(), encoding.Base64Encoder()))
    sifreli = base64.b64encode(kutu.encrypt(deger.encode())).decode()
    api("PUT", f"actions/secrets/{ad}", {"encrypted_value": sifreli, "key_id": anahtar["key_id"]})


def main():
    s = sirlar()
    durum = oku(VERI / "token_durumu.json", {}) or {}
    for h in hesaplar():
        ad = sir_adi(h["ad"])
        tok = s.get(ad)
        if not tok:
            durum[h["ad"]] = {"durum": "yok", "zaman": simdi().isoformat()}
            continue
        if h.get("giris") != "instagram":  # Unified Login sistem kullanıcısı token'ı süresiz
            durum[h["ad"]] = {"durum": "tamam", "not": "süresiz token", "zaman": simdi().isoformat()}
            continue
        try:
            yeni, sure = yenile(tok)
        except IgHata as e:
            durum[h["ad"]] = {"durum": "hata", "hata": str(e)[:300], "zaman": simdi().isoformat()}
            ozet_yaz(f"{h['ad']}: token yenilenemedi — {e}")
            continue
        kayit = {"durum": "tamam", "gun": round(sure / 86400), "zaman": simdi().isoformat()}
        if yeni != tok:
            pat, repo = s.get("GH_PAT"), os.environ.get("GITHUB_REPOSITORY", "malisah61/instaotomat")
            if pat:
                secret_yaz(ad, yeni, pat, repo)
                kayit["not"] = "yeni token secret'a yazıldı"
            else:
                kayit["durum"] = "elle"
                kayit["not"] = "Meta yeni token verdi ama GH_PAT yok; eski token süresi dolunca elle yenile"
        durum[h["ad"]] = kayit
        ozet_yaz(f"{h['ad']}: {kayit['durum']} ({kayit.get('gun', '?')} gün)")
    yaz(VERI / "token_durumu.json", durum)


if __name__ == "__main__":
    main()
