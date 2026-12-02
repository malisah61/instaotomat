"""ACE-Step 1.5 işçisi: konteyner açılınca modeli bir kez yükler, stdin'den JSON istek alır, stdout'a sonuç yazar.

ACE-Step kendi sanal ortamında (/app/.venv) çalışır; Modal fonksiyonu bunu alt süreç olarak başlatır.
Kütüphane de stdout'a yazdığı için sonuç satırları "@@SONUC " ile işaretlenir.
"""
import json
import sys
import tempfile
import traceback


def yaz(d):
    print("@@SONUC " + json.dumps(d), flush=True)


try:
    from acestep.handler import AceStepHandler
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    h = AceStepHandler()
    mesaj, tamam = h.initialize_service(project_root="/app", config_path="acestep-v15-turbo", device="cuda")
    yaz({"hazir": bool(tamam), "mesaj": str(mesaj)[:500]})
except Exception:  # noqa
    yaz({"hazir": False, "mesaj": traceback.format_exc()[-1500:]})
    sys.exit(1)

for satir in sys.stdin:
    try:
        a = json.loads(satir)
        p = GenerationParams(caption=a["aciklama"][:500], lyrics="[Instrumental]", instrumental=True,
                             duration=max(10.0, min(120.0, float(a.get("sure", 30)))), seed=int(a.get("seed", -1)),
                             thinking=False, bpm=a.get("bpm"))
        c = GenerationConfig(batch_size=1, use_random_seed=int(a.get("seed", -1)) < 0, audio_format="mp3")
        r = generate_music(h, None, p, c, save_dir=tempfile.mkdtemp())
        if r.success and r.audios and r.audios[0].get("path"):
            yaz({"yol": r.audios[0]["path"]})
        else:
            yaz({"hata": str(r.error or r.status_message)[:800]})
    except Exception:  # noqa
        yaz({"hata": traceback.format_exc()[-1500:]})
