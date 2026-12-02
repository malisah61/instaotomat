"""Telifsiz arka plan müziği: kod ile bestelenir (numpy), hiçbir hazır parça kullanılmaz → telif riski yok.

Ruh hâline göre ton, tempo, akor dizisi ve enstrüman seçilir; her video için seed farklı olduğundan melodi de farklıdır.
Daha kaliteli yapay zekâ müziği (ACE-Step) varsa önce o denenir; bu modül her zaman çalışan yedektir.

    from muzik import besteleyici
    besteleyici("sakin", 18.0, "/tmp/m.wav", seed=7)
"""
import random
import wave

import numpy as np

SR = 44100

# Ruh hâli → (kök nota MIDI, mod, tempo, akor dereceleri, pad yumuşaklığı, arpej yoğunluğu, vuruş)
RUH = {
    "sakin":    dict(kok=57, mod="minor", bpm=66, akor=[0, 5, 2, 6], arp=0.5, vurus=False),   # Am F C G
    "duygusal": dict(kok=55, mod="minor", bpm=72, akor=[0, 3, 5, 4], arp=0.7, vurus=False),
    "umutlu":   dict(kok=60, mod="major", bpm=84, akor=[0, 4, 5, 3], arp=0.8, vurus=False),   # C G Am F
    "enerjik":  dict(kok=62, mod="minor", bpm=112, akor=[0, 5, 6, 4], arp=1.0, vurus=True),
    "gizemli":  dict(kok=50, mod="minor", bpm=60, akor=[0, 1, 5, 4], arp=0.4, vurus=False),
    "huzur":    dict(kok=53, mod="major", bpm=62, akor=[0, 3, 0, 4], arp=0.4, vurus=False),
}
ESANLAM = {"ney": "tasavvuf", "sufi": "tasavvuf", "tasavvufi": "tasavvuf", "mevlevi": "tasavvuf", "huzurlu": "huzur", "dingin": "sakin", "hüzünlü": "duygusal", "duygulu": "duygusal", "neşeli": "umutlu",
           "mutlu": "umutlu", "coşkulu": "enerjik", "hareketli": "enerjik", "mistik": "gizemli", "manevi": "huzur"}
OLCEK = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10]}


def _hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _akor(kok, mod, derece):
    o = OLCEK[mod]
    return [kok + o[(derece + i) % 7] + 12 * ((derece + i) // 7) for i in (0, 2, 4)]


def _zarf(n, atak, birakma):
    z = np.ones(n)
    a, b = min(int(atak * SR), n // 2), min(int(birakma * SR), n // 2)
    if a:
        z[:a] = np.linspace(0, 1, a)
    if b:
        z[-b:] *= np.linspace(1, 0, b)
    return z


def _pad(frekanslar, sure, rng):
    t = np.arange(int(sure * SR)) / SR
    s = np.zeros_like(t)
    for f in frekanslar:
        for sapma in (-0.12, 0.0, 0.13):  # hafif akortsuzluk → koro etkisi
            fz = f * 2 ** (sapma / 12)
            faz = rng.random() * 6.28
            s += np.sin(2 * np.pi * fz * t + faz) + 0.25 * np.sin(4 * np.pi * fz * t + faz) + 0.1 * np.sin(6 * np.pi * fz * t)
    s *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.2 * t)  # yavaş nefes
    return s / (len(frekanslar) * 3) * _zarf(len(t), sure * 0.35, sure * 0.35)


def _piyano(f, sure):
    t = np.arange(int(sure * SR)) / SR
    s = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (2.2 + k)) for k, a in ((1, 1.0), (2, 0.45), (3, 0.2), (4, 0.08)))
    return s * _zarf(len(t), 0.004, 0.05)


def _vurus(sure):
    t = np.arange(int(sure * SR)) / SR
    return np.sin(2 * np.pi * (45 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 9)


def _yanki(s, gecikmeler=(0.137, 0.211, 0.293, 0.367), geri=0.45, karisim=0.35):
    """Basit tarak filtreli reverb."""
    out = s.copy()
    for g in gecikmeler:
        d = int(g * SR)
        y = np.zeros(len(s) + d * 6)
        y[:len(s)] += s
        for i in range(1, 6):
            y[d * i:d * i + len(s)] += s * geri ** i
        out = out + karisim / len(gecikmeler) * y[:len(s)]
    return out


HICAZ = [0, 1, 4, 5, 7, 8, 10, 12]  # Re Hicaz: Re Mi♭ Fa♯ Sol La Si♭ Do Re (12 ton yaklaşımı)


def _ney(f, sure, rng):
    """Ney benzeri ses: nefes gürültüsü + yumuşak temel ton + geç başlayan vibrato."""
    n = int(sure * SR)
    t = np.arange(n) / SR
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.35) / 0.4, 0, 1)
    faz = 2 * np.pi * np.cumsum(f * vib) / SR
    ton = np.sin(faz) + 0.32 * np.sin(2 * faz) + 0.12 * np.sin(3 * faz)
    spektrum = np.fft.rfft(rng.standard_normal(n))
    frek = np.fft.rfftfreq(n, 1 / SR)
    spektrum *= np.exp(-((frek - f) / (f * 0.35)) ** 2) + 0.15 * np.exp(-((frek - 2 * f) / (f * 0.5)) ** 2)  # perde çevresi
    gurultu = np.fft.irfft(spektrum, n)
    gurultu /= np.sqrt(np.mean(gurultu ** 2)) + 1e-9
    nefes = 0.18 * gurultu
    z = _zarf(n, min(0.25, sure / 3), min(0.45, sure / 2.5))
    return (ton * 0.8 + nefes) * z


def _tasavvuf(sure, hedef, seed):
    rng = np.random.default_rng(seed)
    r = random.Random(seed)
    kok = 62  # Re
    toplam = int((sure + 2) * SR)
    mix = np.zeros(toplam)
    t = np.arange(toplam) / SR
    # dem (drone): Re + La, yavaşça nefes alır
    mix += 0.16 * (np.sin(2 * np.pi * _hz(kok - 24) * t) + 0.6 * np.sin(2 * np.pi * _hz(kok - 17) * t)) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * t))
    # bendir: ağır usul, iki vuruşta bir yumuşak düm
    vur = 60 / 58
    k = 0.0
    while k < sure + 1:
        b = int(k * SR)
        v = _vurus(0.6) * (0.35 if int(k / vur) % 4 == 0 else 0.18)
        mix[b:b + len(v)] += v[:max(0, toplam - b)]
        k += vur * 2
    # ney taksimi: Hicaz dizisinde, uzun notalar, aşağı doğru çözülen cümleler
    zaman, derece = 0.6, r.choice([4, 5, 7])
    while zaman < sure - 0.5:
        uzunluk = r.choice([0.9, 1.3, 1.8, 2.6])
        f = _hz(kok + HICAZ[derece % len(HICAZ)] + (12 if derece >= len(HICAZ) else 0))
        nota = _ney(f, min(uzunluk, sure - zaman), rng) * 0.42
        b = int(zaman * SR)
        mix[b:b + len(nota)] += nota[:max(0, toplam - b)]
        zaman += uzunluk + r.choice([0.0, 0.1, 0.35])
        derece = max(0, min(len(HICAZ) + 2, derece + r.choice([-1, -1, -2, 1, 0, 2])))
        if r.random() < 0.15:
            zaman += 0.8  # nefes arası
    mix = _yanki(mix, gecikmeler=(0.19, 0.27, 0.41, 0.53), geri=0.55, karisim=0.5)
    mix = mix[:int(sure * SR)] * _zarf(int(sure * SR), 1.5, 2.5)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.8
    stereo = np.stack([mix, np.roll(mix, int(0.015 * SR))], axis=1)
    with wave.open(str(hedef), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((stereo * 32767).astype("<i2").tobytes())
    return hedef


def besteleyici(ruh, sure, hedef, seed=0):
    ruh = ESANLAM.get(str(ruh).lower(), str(ruh).lower())
    if ruh == "tasavvuf":
        return _tasavvuf(sure, hedef, seed)
    p = RUH.get(ruh, RUH["sakin"])
    rng = np.random.default_rng(seed)
    r = random.Random(seed)
    vurus_s = 60 / p["bpm"]
    olcu = vurus_s * 4
    toplam = int((sure + 2) * SR)
    mix = np.zeros(toplam)
    akorlar = p["akor"][:]
    if r.random() < 0.5:  # her videoda biraz farklı dizi
        akorlar = akorlar[2:] + akorlar[:2]
    t0, i = 0.0, 0
    while t0 < sure + 1:
        notalar = _akor(p["kok"], p["mod"], akorlar[i % len(akorlar)])
        bas = int(t0 * SR)
        pad = _pad([_hz(n - 12) for n in notalar], olcu * 1.15, rng) * 0.55
        mix[bas:bas + len(pad)] += pad[:toplam - bas]
        # arpej / melodi: akor notaları + ölçek notaları, rastgele ama tona bağlı
        adim = vurus_s / (2 if p["arp"] > 0.6 else 1)
        for k in range(int(olcu / adim)):
            if r.random() > p["arp"]:
                continue
            n = r.choice(notalar) + 12 * r.choice([0, 0, 1])
            nb = int((t0 + k * adim) * SR)
            pn = _piyano(_hz(n), min(2.5, olcu)) * (0.22 if k % 2 else 0.3)
            mix[nb:nb + len(pn)] += pn[:max(0, toplam - nb)]
        if p["vurus"]:
            for k in range(4):
                vb = int((t0 + k * vurus_s) * SR)
                v = _vurus(0.4) * 0.5
                mix[vb:vb + len(v)] += v[:max(0, toplam - vb)]
        t0 += olcu
        i += 1
    mix = _yanki(mix)
    mix = mix[:int(sure * SR)] * _zarf(int(sure * SR), 1.5, 2.5)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.8
    stereo = np.stack([mix, np.roll(mix, int(0.012 * SR))], axis=1)  # hafif genişlik
    with wave.open(str(hedef), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((stereo * 32767).astype("<i2").tobytes())
    return hedef


def yapay_zeka_muzigi(aciklama, sure, hedef, seed=-1):
    """ACE-Step (Modal) ile müzik; MODAL_TOKEN_ID/SECRET yoksa ya da motor kapalıysa None döner."""
    import os

    from ortak import sirlar
    s = sirlar()
    if not (s.get("MODAL_TOKEN_ID") and s.get("MODAL_TOKEN_SECRET")):
        return None
    os.environ.setdefault("MODAL_TOKEN_ID", s["MODAL_TOKEN_ID"])
    os.environ.setdefault("MODAL_TOKEN_SECRET", s["MODAL_TOKEN_SECRET"])
    try:
        import modal
        veri = modal.Cls.from_name("instaotomat-muzik", "Muzik")().uret.remote(aciklama, float(sure), int(seed))
    except Exception as e:  # noqa — motor kurulmamış/hata: kod bestesine düş
        print(f"yapay zekâ müziği alınamadı, kod bestesi kullanılacak: {str(e)[:300]}", flush=True)
        return None
    from pathlib import Path
    hedef = Path(hedef).with_suffix(".mp3")
    hedef.write_bytes(veri)
    return hedef


KUTUPHANE_REPO = "instaotomat-muzik"  # GİZLİ repo: Pixabay vb. dosyaları herkese açık dağıtmamak için
KUTUPHANE_YOL = "kutuphane"
SES_UZANTI = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus")


def _gh(yol, pat, ham=False):
    import json
    import urllib.request
    req = urllib.request.Request(f"https://api.github.com/repos/{yol}", headers={
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github.raw" if ham else "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        veri = r.read()
    return veri if ham else json.loads(veri)


def kutuphaneden(sure, hedef, seed=0, sahip=None, kullanilan=()):
    """Gizli müzik kütüphanesinden rastgele parça seçer, rastgele bir yerinden süre kadar keser (yumuşak giriş/çıkış).
    Kütüphane yok/boşsa None döner."""
    import os
    import subprocess
    from pathlib import Path

    from ortak import sirlar
    pat = sirlar().get("GH_PAT", "")
    sahip = sahip or os.environ.get("GITHUB_REPOSITORY", "malisah61/instaotomat").split("/")[0]
    if not pat:
        return None
    try:
        liste = _gh(f"{sahip}/{KUTUPHANE_REPO}/contents/{KUTUPHANE_YOL}", pat)
    except Exception as e:  # noqa — repo yoksa ya da boşsa
        print(f"müzik kütüphanesi okunamadı: {str(e)[:150]}", flush=True)
        return None
    dosyalar = [d for d in liste if d.get("type") == "file" and d["name"].lower().endswith(SES_UZANTI)]
    if not dosyalar:
        return None
    r = random.Random(seed)
    tazeler = [d for d in dosyalar if d["name"] not in kullanilan] or dosyalar  # yakında kullanılanları tekrar etme
    secilen = r.choice(tazeler)
    ham = Path(str(hedef) + ".kaynak" + Path(secilen["name"]).suffix)
    ham.write_bytes(_gh(f"{sahip}/{KUTUPHANE_REPO}/contents/{KUTUPHANE_YOL}/{secilen['path'].split('/')[-1]}", pat, ham=True))
    try:
        uzunluk = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                        str(ham)], capture_output=True, text=True).stdout.strip() or 0)
    except ValueError:
        uzunluk = 0
    bas = r.uniform(0, max(0.0, min(uzunluk - sure - 1, uzunluk * 0.4))) if uzunluk > sure + 2 else 0
    cikti = Path(hedef).with_suffix(".m4a")
    filtre = f"afade=t=in:d=1.2,afade=t=out:st={max(0, sure - 2):.2f}:d=2"
    if uzunluk and uzunluk < sure:  # kısa parça: döngüyle uzat
        komut = ["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(ham), "-t", f"{sure:.2f}"]
    else:
        komut = ["ffmpeg", "-y", "-v", "error", "-ss", f"{bas:.2f}", "-i", str(ham), "-t", f"{sure:.2f}"]
    subprocess.run(komut + ["-af", filtre, "-c:a", "aac", "-b:a", "160k", str(cikti)], check=True)
    ham.unlink(missing_ok=True)
    return cikti, secilen["name"]


def son_kullanilanlar(hesap_adi, adet=5):
    from ortak import gonderiler
    isimler = [(g.get("muzik") or {}).get("dosya") for g in gonderiler(hesap_adi)]
    return {i for i in isimler[-adet:] if i}


def muzik_hazirla(aciklama, ruh, sure, hedef, seed=0, hesap=None):
    """Sıra: gizli müzik kütüphanesi (hesapta kapatılmadıysa) → yapay zekâ (ACE-Step) → kod bestesi.
    (dosya yolu, kaynak[, dosya adı]) döner."""
    if hesap is None or hesap.get("kutuphane", True):
        k = kutuphaneden(sure + 1, hedef, seed, kullanilan=son_kullanilanlar(hesap["ad"]) if hesap else ())
        if k:
            return k[0], f"Müzik kütüphanesi: {k[1]}"
    yol = yapay_zeka_muzigi(aciklama, sure + 1, hedef, seed) if aciklama else None
    if yol:
        return yol, "ACE-Step (yapay zekâ)"
    return besteleyici(ruh, sure + 1, str(hedef).rsplit(".", 1)[0] + ".wav", seed), f"kod bestesi ({ruh})"
