"""Ortak yardımcılar: veri dosyaları, gizli anahtarlar, zaman."""
import datetime as dt
import json
import os
import re
import secrets
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "veri"
GONDERILER = VERI / "gonderiler"
MEDYA = KOK / "medya"
TR = dt.timezone(dt.timedelta(hours=3))

VARSAYILAN_AYAR = {
    "llm_url": "https://evren-llmapi.ssyz.org.tr/v1",
    "llm_model": "otomatik",
    "motor_url": "https://malisah61--sprite-atolye-motor-web.us-east.modal.run",
    "site_url": "https://malisah61.github.io/instaotomat",
    "ig_surum": "v27.0",
}


def oku(yol, varsayilan=None):
    yol = Path(yol)
    if not yol.exists():
        return varsayilan
    return json.loads(yol.read_text(encoding="utf-8"))


def yaz(yol, veri):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ayar():
    a = dict(VARSAYILAN_AYAR)
    a.update(oku(VERI / "ayar.json", {}) or {})
    return a


def hesaplar(sadece=""):
    liste = (oku(VERI / "hesaplar.json", {"hesaplar": []}) or {}).get("hesaplar", [])
    liste = [h for h in liste if h.get("aktif", True)]
    if sadece:
        liste = [h for h in liste if h["ad"] == sadece]
    return liste


def hesap_kaydet(hesap):
    d = oku(VERI / "hesaplar.json", {"hesaplar": []})
    for i, h in enumerate(d["hesaplar"]):
        if h["ad"] == hesap["ad"]:
            d["hesaplar"][i] = hesap
    yaz(VERI / "hesaplar.json", d)


def sir_adi(hesap_adi):
    return "IG_" + re.sub(r"[^A-Z0-9]", "_", hesap_adi.upper())


def sirlar():
    """Actions'ta SIRLAR=${{ toJSON(secrets) }} ile gelir; yerelde ortam değişkenleri."""
    s = {}
    try:
        s = json.loads(os.environ.get("SIRLAR") or "{}")
    except json.JSONDecodeError:
        pass
    for k, v in os.environ.items():
        if k.startswith("IG_") or k in ("LLM_ANAHTAR", "EVREN_ANAHTAR", "SPRITE_KEY", "GH_PAT"):
            s.setdefault(k, v)
    return s


def token(hesap):
    return sirlar().get(sir_adi(hesap["ad"]), "")


def simdi():
    return dt.datetime.now(TR)


def zaman_oku(s):
    if not s:
        return None
    z = dt.datetime.fromisoformat(s)
    return z if z.tzinfo else z.replace(tzinfo=TR)


def yeni_id(hesap_adi):
    return f"{simdi():%Y%m%d-%H%M%S}-{hesap_adi}-{secrets.token_hex(2)}"


def gonderiler(hesap_adi=None):
    out = []
    for p in sorted(GONDERILER.glob("*.json")):
        g = oku(p)
        if g and (hesap_adi is None or g.get("hesap") == hesap_adi):
            out.append(g)
    return out


def gonderi_kaydet(g):
    yaz(GONDERILER / f"{g['id']}.json", g)


def bos_saatler(hesap, gun_sayisi=3, simdi_=None):
    """Hesabın paylaşım saatlerinden önümüzdeki günlerde henüz dolmamış olanlar."""
    simdi_ = simdi_ or simdi()
    dolu = {g["zaman"][:16] for g in gonderiler(hesap["ad"])
            if g.get("zaman") and g.get("durum") in ("taslak", "onayli", "paylasildi")}
    gunler = set(hesap.get("gunler") or range(7))  # 0=Pazartesi
    out = []
    for i in range(gun_sayisi + 1):
        gun = (simdi_ + dt.timedelta(days=i)).date()
        if gun.weekday() not in gunler:
            continue
        for saat in hesap.get("saatler") or ["19:00"]:
            hh, mm = (int(x) for x in saat.split(":"))
            z = dt.datetime(gun.year, gun.month, gun.day, hh, mm, tzinfo=TR)
            if z <= simdi_ + dt.timedelta(minutes=30):
                continue
            if z.isoformat()[:16] not in dolu:
                out.append(z)
    return out


def ozet_yaz(satir):
    """GitHub Actions özet sayfasına ve konsola yaz."""
    print(satir, flush=True)
    yol = os.environ.get("GITHUB_STEP_SUMMARY")
    if yol:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(satir + "\n")
