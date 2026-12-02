"""Görsel düzenleme ve Reels videosu (Pillow + ffmpeg)."""
import io
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

YAZI_TIPI = str(Path(__file__).with_name("yazi.ttf"))
GONDERI = (1080, 1350)  # 4:5 dikey gönderi
REELS = (1080, 1920)    # 9:16


def kapla(im, boyut):
    """Görseli boşluk bırakmadan hedef boyuta kırparak sığdırır."""
    im = im.convert("RGB")
    gw, gy = boyut
    oran = max(gw / im.width, gy / im.height)
    im = im.resize((round(im.width * oran), round(im.height * oran)), Image.LANCZOS)
    x = (im.width - gw) // 2
    y = (im.height - gy) // 2
    return im.crop((x, y, x + gw, y + gy))


def _sar(ciz, metin, font, genislik):
    satirlar, satir = [], ""
    for kelime in metin.split():
        dene = f"{satir} {kelime}".strip()
        if ciz.textlength(dene, font=font) <= genislik:
            satir = dene
        else:
            if satir:
                satirlar.append(satir)
            satir = kelime
    if satir:
        satirlar.append(satir)
    return satirlar


def yazi_katmani(boyut, metin, konum="alt", olcek=1.0):
    """Saydam katman: yarı saydam koyu şerit üstünde beyaz kalın yazı."""
    w, h = boyut
    kat = Image.new("RGBA", boyut, (0, 0, 0, 0))
    if not metin:
        return kat
    ciz = ImageDraw.Draw(kat)
    boy = int(w * 0.058 * olcek)
    font = ImageFont.truetype(YAZI_TIPI, boy)
    satirlar = _sar(ciz, metin, font, w * 0.84)
    while len(satirlar) > 4 and boy > 28:
        boy -= 4
        font = ImageFont.truetype(YAZI_TIPI, boy)
        satirlar = _sar(ciz, metin, font, w * 0.84)
    satir_y = int(boy * 1.25)
    blok = satir_y * len(satirlar) + boy
    y0 = int(h * 0.80) - blok // 2 if konum == "alt" else int(h * 0.5) - blok // 2
    ciz.rounded_rectangle((int(w * 0.05), y0, int(w * 0.95), y0 + blok), radius=int(boy * 0.6), fill=(0, 0, 0, 150))
    y = y0 + boy // 2
    for s in satirlar:
        ciz.text(((w - ciz.textlength(s, font=font)) / 2, y), s, font=font, fill=(255, 255, 255, 255))
        y += satir_y
    return kat


def gonderi_gorseli(png, yazi="", boyut=GONDERI):
    im = kapla(Image.open(io.BytesIO(png)), boyut)
    if yazi:
        im = Image.alpha_composite(im.convert("RGBA"), yazi_katmani(boyut, yazi)).convert("RGB")
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue()


def sahne_sureleri(yazilar, hedef_toplam=30.0, gecis=0.5, en_az=4.0, en_cok=9.0):
    """Her sahnenin süresi: yazıyı rahat okuyacak kadar (≈2,3 kelime/sn + 1,5 sn), toplam hedefe yaklaştırılır."""
    okuma = [max(en_az, min(en_cok, len((y or "").split()) / 2.3 + 1.5)) for y in yazilar]
    toplam = sum(okuma) - gecis * (len(okuma) - 1)
    if toplam < hedef_toplam:  # kısa kaldıysa sahneleri eşit uzat (yavaş yakınlaşma daha uzun sürer)
        ek = (hedef_toplam - toplam) / len(okuma)
        okuma = [min(en_cok + 3, o + ek) for o in okuma]
    return [round(o, 2) for o in okuma]


def reels_videosu(sahneler, hedef, sahne_suresi=3.5, fps=30, muzik=None, sureler=None):
    """sahneler: [(png_bayt, yazi), ...] → yavaş yakınlaşan, yazılı, geçişli 9:16 MP4.
    sureler: sahne başına saniye listesi (yoksa hepsi sahne_suresi).
    muzik: ses dosyası yolu (yoksa sessiz ses izi — Instagram sessiz videoyu bazen reddediyor)."""
    hedef = Path(hedef)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        klipler = []
        sureler = list(sureler or [sahne_suresi] * len(sahneler))
        for i, (png, yazi) in enumerate(sahneler):
            sahne_suresi = sureler[i]
            kare = int(sahne_suresi * fps)
            # Yakınlaşma payı için hedefin %20 büyüğünde hazırla
            buyuk = kapla(Image.open(io.BytesIO(png)), (int(REELS[0] * 1.2), int(REELS[1] * 1.2)))
            buyuk.save(t / f"g{i}.jpg", quality=92)
            yazi_katmani(REELS, yazi, olcek=1.1).save(t / f"y{i}.png")
            yon = "in" if i % 2 == 0 else "out"
            hiz = 0.18 / kare  # sahne boyunca toplam %18 yakınlaşma, süre ne olursa olsun yumuşak
            z = f"min(1+{hiz:.6f}*on,1.2)" if yon == "in" else f"max(1.18-{hiz:.6f}*on,1)"
            filtre = (f"[0:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={kare}:"
                      f"s={REELS[0]}x{REELS[1]}:fps={fps},format=yuv420p[a];"
                      f"[1:v]format=rgba,fade=in:st=0.3:d=0.5:alpha=1[y];[a][y]overlay=0:0,format=yuv420p[v]")
            klip = t / f"k{i}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(t / f"g{i}.jpg"), "-loop", "1",
                            "-t", str(sahne_suresi), "-i", str(t / f"y{i}.png"), "-filter_complex", filtre,
                            "-map", "[v]", "-frames:v", str(kare), "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "21", "-r", str(fps), str(klip)], check=True)
            klipler.append(klip)
        # Klipler arası yumuşak geçiş (xfade) + sessiz AAC ses (Instagram sessiz videoyu bazen reddediyor)
        gecis = 0.5
        girdiler, filtre, son = [], "", "[0:v]"
        for k in klipler:
            girdiler += ["-i", str(k)]
        for i in range(1, len(klipler)):
            ofset = sum(sureler[:i]) - i * gecis
            cikis = f"[x{i}]"
            filtre += f"{son}[{i}:v]xfade=transition=fade:duration={gecis}:offset={ofset:.2f}{cikis};"
            son = cikis
        toplam = sum(sureler) - (len(klipler) - 1) * gecis
        komut = ["ffmpeg", "-y", "-loglevel", "error", *girdiler]
        if muzik:
            komut += ["-i", str(muzik)]
        else:
            komut += ["-f", "lavfi", "-t", f"{toplam:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        ses_filtre = f"[{len(klipler)}:a]atrim=0:{toplam:.2f},afade=t=in:d=0.8,afade=t=out:st={max(0, toplam - 1.5):.2f}:d=1.5,volume=0.9[ses]"
        filtre += ses_filtre
        komut += ["-filter_complex", filtre, "-map", son if len(klipler) > 1 else "0:v", "-map", "[ses]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                  "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
                  str(hedef)]
        hedef.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(komut, check=True)
    return hedef
