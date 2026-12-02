"""InstaOtomat müzik motoru — ACE-Step 1.5 (MIT lisansı; üretilen müzik ticari kullanıma serbest).

Kurulum: .github/workflows/muzik.yml → `modal deploy muzik/app.py` (MODAL_TOKEN_ID / MODAL_TOKEN_SECRET secret'ları).
Kullanım (bulut/muzik.py): modal.Cls.from_name("instaotomat-muzik", "Muzik")().uret.remote(aciklama, sure, seed)
→ mp3 baytları. Model ağırlıkları "instaotomat-muzik-ckpt" Volume'unda kalır (ilk çağrıda bir kez iner).
"""
import json
import subprocess
from pathlib import Path

import modal

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg", "libsndfile1", "build-essential", "curl")
    .pip_install("uv")
    .run_commands(
        "git clone --depth 1 https://github.com/ACE-Step/ACE-Step-1.5 /app",
        "cd /app && uv sync --frozen --no-dev --python 3.11",
    )
    .env({"ACESTEP_CHECKPOINTS_DIR": "/ckpt", "TOKENIZERS_PARALLELISM": "false", "HF_HUB_ENABLE_HF_TRANSFER": "0"})
    .add_local_file(Path(__file__).with_name("ace_isci.py"), "/app/ace_isci.py")
)

app = modal.App("instaotomat-muzik")
ckpt = modal.Volume.from_name("instaotomat-muzik-ckpt", create_if_missing=True)


@app.cls(image=image, gpu="T4", volumes={"/ckpt": ckpt}, timeout=1200, scaledown_window=90, max_containers=1)
class Muzik:
    @modal.enter()
    def baslat(self):
        self.isci = subprocess.Popen(["/app/.venv/bin/python", "/app/ace_isci.py"], cwd="/app",
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.hazir = self._oku()
        ckpt.commit()  # ilk açılışta inen ağırlıklar kalıcı olsun

    def _oku(self):
        for satir in self.isci.stdout:
            if satir.startswith("@@SONUC "):
                return json.loads(satir[8:])
            print(satir, end="", flush=True)
        return {"hata": "işçi kapandı"}

    @modal.method()
    def uret(self, aciklama: str, sure: float = 30, seed: int = -1) -> bytes:
        if not self.hazir.get("hazir"):
            raise RuntimeError("ACE-Step yüklenemedi: " + str(self.hazir.get("mesaj")))
        self.isci.stdin.write(json.dumps({"aciklama": aciklama, "sure": sure, "seed": seed}) + "\n")
        self.isci.stdin.flush()
        d = self._oku()
        if "yol" not in d:
            raise RuntimeError("müzik üretilemedi: " + str(d.get("hata")))
        return Path(d["yol"]).read_bytes()


@app.local_entrypoint()
def dene(aciklama: str = "calm ambient piano with soft strings, peaceful, spiritual", sure: float = 20):
    veri = Muzik().uret.remote(aciklama, sure, 7)
    Path("deneme.mp3").write_bytes(veri)
    print(f"deneme.mp3 hazır: {len(veri)} bayt")
