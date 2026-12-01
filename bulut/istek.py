"""Uygulamanın yazdığı istek dosyalarını (istekler/*.json) sırayla işler.

Uygulama işleri workflow_dispatch ile başlatınca GitHub her çalıştırmayı onay bekletiyordu; bunun yerine
istek dosyası push'lanır, istek.yml push ile onaysız çalışır. Dosya: {"is": "uret|paylas|yorum|baglan", "girdiler": {...}}
"""
import json
import subprocess
import sys
from pathlib import Path

from ortak import KOK, ozet_yaz

KLASOR = KOK / "istekler"
BULUT = Path(__file__).resolve().parent


def komut(is_, g):
    py = [sys.executable]
    if is_ == "uret":
        return py + [str(BULUT / "uret.py"), "--hesap", g.get("hesap", ""), "--adet", str(g.get("adet", "0") or "0"),
                     "--konu", g.get("konu", ""), "--tur", g.get("tur", "karisik") or "karisik"]
    if is_ == "paylas":
        return py + [str(BULUT / "paylas.py"), "--id", g.get("id", "")]
    if is_ == "yorum":
        return py + [str(BULUT / "yorum.py")]
    if is_ == "baglan":
        return py + [str(BULUT / "baglan.py"), "--hesap", g.get("hesap", ""), "--kod", g.get("kod", "")]
    return None


def main():
    dosyalar = sorted(p for p in KLASOR.glob("*.json"))
    # Bağlama kodu birkaç dakikada geçersizleşir: önce onlar
    dosyalar.sort(key=lambda p: 0 if '"baglan"' in p.read_text(encoding="utf-8") else 1)
    hata = 0
    for p in dosyalar:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            d = {}
        p.unlink()
        k = komut(d.get("is"), d.get("girdiler") or {})
        if not k:
            ozet_yaz(f"Bilinmeyen istek: {p.name}")
            continue
        ozet_yaz(f"### {d['is']}")
        if subprocess.run(k, cwd=KOK).returncode != 0:
            hata += 1
    sys.exit(1 if hata else 0)


if __name__ == "__main__":
    main()
