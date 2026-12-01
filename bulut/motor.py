"""Sprite Atölye GPU motoruna görsel siparişi (Modal). Anahtar: SPRITE_KEY secret'ı.

İş kuyruğu: POST /is/generate → {"is": id}, GET /is/<id> yoklanır (sprite-atolye/modal/motor_istemci.py ile aynı).
"""
import base64
import json
import time
import urllib.error
import urllib.request

from ortak import ayar, sirlar

NEGATIF = ("text, letters, words, watermark, logo, signature, caption, blurry, lowres, deformed, bad anatomy, "
           "extra fingers, cropped, frame, border, collage, split screen")


INSAN_NEGATIF = "face, human face, portrait, person, people, man, woman, celebrity, politician, crowd"


def _istek(url, veri, anahtar, zaman):
    h = {"X-Sprite-Key": anahtar}
    if veri is not None:
        h["Content-Type"] = "application/json"
        veri = json.dumps(veri).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(url, data=veri, headers=h), timeout=zaman))


def _hizala(v):
    return max(512, min(1216, int(v) // 64 * 64))


class Motor:
    def __init__(self, istek=None):
        self.url = ayar()["motor_url"].rstrip("/")
        self.anahtar = sirlar().get("SPRITE_KEY", "")
        self._istek = istek or _istek
        if not self.anahtar:
            raise SystemExit("SPRITE_KEY tanımlı değil — uygulamada Ayarlar > Sprite Atölye anahtarını gir.")

    def ciz(self, tarif, genislik, yukseklik, stil="other", seed=0, sure=1500, insan_yok=False):
        """Tek görsel üretir, PNG baytları döner. insan_yok: yüz/kişi çizilmesin (gerçek kişiye benzemesin)."""
        negatif = NEGATIF + (", " + INSAN_NEGATIF if insan_yok else "")
        govde = {"prompt": tarif, "negative": negatif, "seed": seed, "n": 1,
                 "width": _hizala(genislik), "height": _hizala(yukseklik),
                 "style": "other", "auto": False, "transparent": False, "dersler": False, "hires": True}
        if stil in ("cartoon", "dark", "chibi"):
            govde["lora"] = stil
        if stil == "pixel":
            govde["style"] = "pixel"
            govde["hires"] = False
        sonuc = self._cagir("generate", govde, sure)
        return base64.b64decode(sonuc["images"][0])

    def _cagir(self, tur, govde, sure):
        for i in range(3):
            try:
                is_id = self._istek(f"{self.url}/is/{tur}", govde, self.anahtar, 600)["is"]
                break
            except urllib.error.HTTPError as e:
                if e.code in (404, 405):
                    return self._istek(f"{self.url}/{tur}", govde, self.anahtar, 900)
                if e.code == 401:
                    raise SystemExit("Sprite Atölye anahtarı (SPRITE_KEY) yanlış") from None
                print(f"motor iş almadı ({i + 1}/3): HTTP {e.code}", flush=True)
            except Exception as e:  # noqa — soğuk başlangıç
                print(f"motor iş almadı ({i + 1}/3): {e}", flush=True)
            time.sleep(15)
        else:
            raise SystemExit("motor iş kabul etmedi")
        bitis, hata = time.time() + sure, 0
        while time.time() < bitis:
            time.sleep(4)
            try:
                d = self._istek(f"{self.url}/is/{is_id}", None, self.anahtar, 120)
                hata = 0
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise SystemExit("motor işi kayboldu (yeniden başladı)") from None
                hata += 1
            except Exception:  # noqa
                hata += 1
            else:
                if d.get("durum") == "bitti":
                    return d["sonuc"]
                if d.get("durum") == "hata":
                    raise SystemExit(f"motor hatası: {d.get('detay')}")
                continue
            if hata > 8:
                raise SystemExit("motora ulaşılamıyor")
        raise SystemExit("motor zaman aşımı")
