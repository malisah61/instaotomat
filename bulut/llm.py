"""Metin üretimi: OpenAI uyumlu /chat/completions (varsayılan EVREN). Anahtar: LLM_ANAHTAR secret'ı."""
import json
import re
import urllib.error
import urllib.request

from ortak import ayar, sirlar

ONCELIK = [r"deepseek-v\d", r"glm", r"qwen3|qwen-3", r"kimi", r"deepseek", r"qwen", r"llama", r"gpt", r"gemini"]
# Sohbet için uygun olmayan modeller (OCR, görsel, ses, gömme…) hiç denenmez
SOHBET_DISI = r"embed|whisper|tts|rerank|guard|vision|image|audio|ocr|-vl\b|vl-|coder|math"


def _istek(url, anahtar, govde=None, zaman=300):
    h = {"Authorization": f"Bearer {anahtar}"}
    if govde is not None:
        h["Content-Type"] = "application/json"
        govde = json.dumps(govde).encode()
    req = urllib.request.Request(url, data=govde, headers=h)
    with urllib.request.urlopen(req, timeout=zaman) as r:
        return json.load(r)


def model_sec(modeller):
    adaylar = [m for m in modeller if not re.search(SOHBET_DISI, m, re.I)]
    adaylar = adaylar or modeller

    def puan(m):
        for i, k in enumerate(ONCELIK):
            if re.search(k, m, re.I):
                return 100 - i * 10
        return 0

    return sorted(adaylar, key=puan, reverse=True)[0] if adaylar else None


def json_ayikla(metin):
    """Model cevabındaki ilk JSON nesnesini/listesini çıkarır (``` blokları, düşünme metni vb. atılır)."""
    metin = re.sub(r"<think>.*?</think>", "", metin, flags=re.S)
    m = re.search(r"```(?:json)?\s*(.*?)```", metin, re.S)
    if m:
        metin = m.group(1)
    for ac, kapa in (("{", "}"), ("[", "]")):
        bas = metin.find(ac)
        son = metin.rfind(kapa)
        if bas != -1 and son > bas:
            try:
                return json.loads(metin[bas:son + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("cevapta JSON bulunamadı: " + metin[:300])


class Llm:
    def __init__(self, istek=None):
        a = ayar()
        s = sirlar()
        self.url = a["llm_url"].rstrip("/")
        self.anahtar = s.get("LLM_ANAHTAR") or s.get("EVREN_ANAHTAR") or ""
        self.model = a.get("llm_model") or "otomatik"
        self._istek = istek or _istek
        if not self.anahtar:
            raise SystemExit("LLM_ANAHTAR tanımlı değil — uygulamada Ayarlar > Metin yapay zekâsı anahtarını gir.")

    def _modeller(self):
        try:
            d = self._istek(f"{self.url}/models", self.anahtar)
            return [str(m.get("id") or m.get("name")) for m in d.get("data", d.get("models", []))]
        except Exception as e:  # noqa
            print(f"model listesi alınamadı: {e}", flush=True)
            return []

    def _adaylar(self):
        if self.model and self.model != "otomatik":
            return [self.model]
        liste = self._modeller()
        secili = model_sec(liste)
        sirali = ([secili] if secili else []) + [m for m in sorted(liste, key=lambda m: m != secili)
                                                  if m != secili and not re.search(SOHBET_DISI, m, re.I)]
        return (sirali or ["deepseek-v4.1-flash"])[:4]

    def sor(self, sistem, kullanici, sicaklik=0.8):
        mesajlar = [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}]
        hatalar = []
        for model in self._adaylar():
            for ek in ({"chat_template_kwargs": {"enable_thinking": False, "thinking": False}}, {}):
                govde = {"model": model, "temperature": sicaklik, "messages": mesajlar, **ek}
                try:
                    d = self._istek(f"{self.url}/chat/completions", self.anahtar, govde)
                    self.model = model
                    return d["choices"][0]["message"]["content"]
                except urllib.error.HTTPError as e:
                    govde_metni = e.read().decode("utf-8", "replace")[:300]
                    hatalar.append(f"{model}: HTTP {e.code} {govde_metni}")
                    print(hatalar[-1], flush=True)
                    if e.code in (401, 402, 403):  # anahtar/kredi sorunu: başka model denemenin anlamı yok
                        raise SystemExit("Metin yapay zekâsı reddetti (anahtar ya da kredi): " + hatalar[-1]) from None
                except Exception as e:  # noqa — zaman aşımı vb.
                    hatalar.append(f"{model}: {e}")
                    print(hatalar[-1], flush=True)
        raise SystemExit("Metin yapay zekâsı cevap vermedi:\n" + "\n".join(hatalar[-4:]))

    def json_sor(self, sistem, kullanici, sicaklik=0.8):
        son = None
        for _ in range(2):
            try:
                return json_ayikla(self.sor(sistem, kullanici, sicaklik))
            except ValueError as e:
                son = e
        raise SystemExit(f"model geçerli JSON vermedi: {son}")
