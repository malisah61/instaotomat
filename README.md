# InstaOtomat

Birden çok Instagram hesabı için: yapay zekâyla **gönderi / carousel / Reels üretimi**, **zamanlanmış paylaşım**,
**yorumlara cevap taslağı**. Telefonda APK, tarayıcıda web paneli. Her şey önce taslak olarak gelir, onaylayınca paylaşılır.

- Web: https://malisah61.github.io/instaotomat/
- APK: [Releases → son](https://github.com/malisah61/instaotomat/releases/tag/son) → `InstaOtomat.apk`

## Nasıl çalışır

| Bulut işi | Ne zaman | Ne yapar |
|---|---|---|
| `uret.yml` | her gece 03:07 + "Üret" düğmesi | LLM fikir/metin/etiket yazar → Sprite Atölye görselleri çizer → görsel 1080×1350, Reels 1080×1920 video (yakınlaşma + yazı + geçiş) → taslak |
| `paylas.yml` | 15 dakikada bir + "Şimdi paylaş" | zamanı gelen onaylı gönderileri resmi Instagram API ile paylaşır |
| `yorum.yml` | saatte bir | yeni yorumları toplar, cevap taslağı yazar, onaylananları gönderir |
| `jeton.yml` | haftada bir | yalnızca eski Instagram Login token'larının 60 günlük süresini yeniler (Unified token'lar süresiz) |

Veri `veri/` klasöründe (hesaplar, gönderiler, yorumlar), görseller `medya/` klasöründe; Instagram görselleri
GitHub Pages adresinden çeker. Uygulama bu dosyaları GitHub API ile okuyup yazar.

## Kurulum (bir kez)

1. **Settings → Pages → Source: GitHub Actions**
2. **Settings → Secrets and variables → Actions → New repository secret**:
   - `LLM_ANAHTAR` — metin yapay zekâsı anahtarı (varsayılan EVREN; başka OpenAI uyumlu servis için `veri/ayar.json`'da `llm_url`)
   - `SPRITE_KEY` — Sprite Atölye motor anahtarı
   - her hesap için `IG_<KISAAD>` — Instagram token'ı (uygulama hesap kartında adı gösterir)
   - isteğe bağlı `GH_PAT` — Meta token'ı yeni dizeyle yenilerse secret'ı otomatik güncellemek için (Secrets: Read and write)
3. Instagram hesabı **Profesyonel** (İşletme/Üretici) olmalı. Token: developers.facebook.com → uygulama →
   Use cases → Manage messaging & content on Instagram → Customize → *API setup with Unified login* →
   Create new configuration → redirect URL `https://malisah61.github.io/instaotomat/` → 2. adımda hesabı
   Instagram Tester yap, daveti kabul et → *Generate token* (süresiz sistem kullanıcısı token'ı).
   Eski "Instagram login" token'ı kullanan hesaplar için `veri/hesaplar.json`'da hesaba `"giris": "instagram"` ekle.
4. Uygulamada GitHub token'ı gir (fine-grained, yalnızca bu repo: Contents + Actions okuma/yazma, Secrets okuma).

## Bilinçli olarak yok

Başka profillere otomatik beğeni/yorum/takip yok: resmi API izin vermiyor, taklit botlar hesabı kapattırır.

## Geliştirme

```bash
python3 -m unittest discover test   # ağsız testler (Pillow + ffmpeg gerekir)
npm run check
```
