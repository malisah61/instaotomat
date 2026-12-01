"""Instagram API — resmi uç noktalar.

İki giriş türü desteklenir:
- Unified Login (yeni uygulamalar, varsayılan): graph.facebook.com, sistem kullanıcısı token'ı (süresiz),
  hesap kimliği GET /me/assigned_instagram_accounts.
- Instagram Login (eski uygulamalar): graph.instagram.com, 60 günlük token, kimlik GET /me.
Yayınlama, yorum ve cevap uç noktaları ikisinde de aynı yollardır.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

KOK = "https://graph.instagram.com"
FB_KOK = "https://graph.facebook.com"


class IgHata(Exception):
    pass


class Instagram:
    def __init__(self, token, surum="v27.0", istek=None, giris="unified"):
        self.token = token
        self.surum = surum
        self.giris = giris
        self.kok = KOK if giris == "instagram" else FB_KOK
        self._istek = istek or _http  # testlerde sahte istek verilir

    def _url(self, yol):
        return f"{self.kok}/{self.surum}/{yol.lstrip('/')}"

    def get(self, yol, **p):
        p["access_token"] = self.token
        return self._istek("GET", self._url(yol) + "?" + urllib.parse.urlencode(p), None)

    def post(self, yol, **p):
        p["access_token"] = self.token
        return self._istek("POST", self._url(yol), urllib.parse.urlencode(p).encode())

    # --- hesap ---
    def ben(self):
        """{"id": hesap kimliği, "username": ...}"""
        if self.giris == "instagram":
            d = self.get("me", fields="user_id,username")
            return {"id": d.get("user_id") or d.get("id"), "username": d.get("username", "")}
        liste = self.get("me/assigned_instagram_accounts", fields="id,username").get("data", [])
        if not liste:
            raise IgHata("token'a bağlı Instagram hesabı yok (token oluştururken hesabı seçtin mi?)")
        return {"id": liste[0]["id"], "username": liste[0].get("username", ""), "hepsi": liste}

    # --- paylaşım ---
    def _bekle(self, kap_id, sure=600):
        bitis = time.time() + sure
        while time.time() < bitis:
            d = self.get(kap_id, fields="status_code,status")
            kod = d.get("status_code")
            if kod == "FINISHED":
                return
            if kod in ("ERROR", "EXPIRED"):
                raise IgHata(f"medya işlenemedi: {d.get('status')}")
            time.sleep(8)
        raise IgHata("medya işleme zaman aşımı")

    def _yayinla(self, ig_id, kap_id):
        self._bekle(kap_id)
        return self.post(f"{ig_id}/media_publish", creation_id=kap_id)["id"]

    def gorsel_paylas(self, ig_id, url, metin):
        kap = self.post(f"{ig_id}/media", image_url=url, caption=metin)["id"]
        return self._yayinla(ig_id, kap)

    def carousel_paylas(self, ig_id, urller, metin):
        cocuklar = [self.post(f"{ig_id}/media", image_url=u, is_carousel_item="true")["id"] for u in urller]
        for c in cocuklar:
            self._bekle(c)
        kap = self.post(f"{ig_id}/media", media_type="CAROUSEL", children=",".join(cocuklar), caption=metin)["id"]
        return self._yayinla(ig_id, kap)

    def reels_paylas(self, ig_id, video_url, metin, kapak_url=None):
        p = dict(media_type="REELS", video_url=video_url, caption=metin, share_to_feed="true")
        if kapak_url:
            p["cover_url"] = kapak_url
        kap = self.post(f"{ig_id}/media", **p)["id"]
        return self._yayinla(ig_id, kap)

    def kalici_link(self, medya_id):
        try:
            return self.get(medya_id, fields="permalink").get("permalink", "")
        except IgHata:
            return ""

    # --- yorumlar ---
    def son_medyalar(self, ig_id, adet=10):
        return self.get(f"{ig_id}/media", fields="id,caption,timestamp,permalink,comments_count", limit=adet).get("data", [])

    def yorumlar(self, medya_id):
        return self.get(f"{medya_id}/comments", fields="id,text,username,timestamp,replies{id,username}",
                        limit=50).get("data", [])

    def cevapla(self, yorum_id, mesaj):
        return self.post(f"{yorum_id}/replies", message=mesaj)["id"]


def yenile(token, istek=None):
    """Uzun ömürlü token'ı yeniler (en az 24 saatlik olmalı). Yeni token ve süre (sn) döner."""
    istek = istek or _http
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
    d = istek("GET", f"{KOK}/refresh_access_token?{q}", None)
    return d["access_token"], d.get("expires_in", 0)


def _http(yontem, url, govde):
    req = urllib.request.Request(url, data=govde, method=yontem)
    for deneme in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            metin = e.read().decode("utf-8", "replace")
            try:
                hata = json.loads(metin).get("error", {})
                mesaj = hata.get("error_user_msg") or hata.get("message") or metin
            except json.JSONDecodeError:
                mesaj = metin
            if e.code >= 500 and deneme < 2:
                time.sleep(10)
                continue
            raise IgHata(f"HTTP {e.code}: {mesaj[:400]}") from None
        except urllib.error.URLError as e:
            if deneme < 2:
                time.sleep(10)
                continue
            raise IgHata(f"bağlantı hatası: {e}") from None
