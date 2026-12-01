"""Metin üretimi: OpenAI uyumlu /chat/completions (varsayılan EVREN). Anahtar: LLM_ANAHTAR secret'ı."""
import json
import re
import urllib.error
import urllib.request

from ortak import ayar, sirlar

ONCELIK = [r"deepseek", r"glm", r"qwen", r"kimi", r"llama", r"gpt", r"gemini"]


def _istek(url, anahtar, govde=None, zaman=300):
    h = {"Authorization": f"Bearer {anahtar}"}
    if govde is not None:
        h["Content-Type"] = "application/json"
        govde = json.dumps(govde).encode()
    req = urllib.request.Request(url, data=govde, headers=h)
    with urllib.request.urlopen(req, timeout=zaman) as r:
        return json.load(r)


def model_sec(modeller):
    adaylar = [m for m in modeller if not re.search(r"embed|whisper|tts|rerank|guard|vision|image|audio", m, re.I)]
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

    def _model(self):
        if self.model and self.model != "otomatik":
            return self.model
        try:
            d = self._istek(f"{self.url}/models", self.anahtar)
            liste = [str(m.get("id") or m.get("name")) for m in d.get("data", d.get("models", []))]
            self.model = model_sec(liste) or "deepseek-v4.1-flash"
        except Exception:  # noqa — liste alınamazsa bilinen modelle dene
            self.model = "deepseek-v4.1-flash"
        return self.model

    def sor(self, sistem, kullanici, sicaklik=0.8):
        govde = {"model": self._model(), "temperature": sicaklik,
                 "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
                 "chat_template_kwargs": {"enable_thinking": False, "thinking": False}}
        try:
            d = self._istek(f"{self.url}/chat/completions", self.anahtar, govde)
        except urllib.error.HTTPError as e:
            if e.code == 400:  # sunucu düşünme parametresini tanımıyorsa onsuz dene
                govde.pop("chat_template_kwargs")
                d = self._istek(f"{self.url}/chat/completions", self.anahtar, govde)
            else:
                raise SystemExit(f"metin yapay zekâsı hata verdi: HTTP {e.code} {e.read()[:300]!r}")
        return d["choices"][0]["message"]["content"]

    def json_sor(self, sistem, kullanici, sicaklik=0.8):
        son = None
        for _ in range(2):
            try:
                return json_ayikla(self.sor(sistem, kullanici, sicaklik))
            except ValueError as e:
                son = e
        raise SystemExit(f"model geçerli JSON vermedi: {son}")
