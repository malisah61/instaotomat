# InstaOtomat — geliştirici notları

Mehmet Ali'nin çok hesaplı Instagram otomasyon uygulaması. Onunla **Türkçe** konuş. PR açma; işi bitirip doğrudan `main`'e gönder.

## Yapı
- `bulut/` Python (yalnızca stdlib + Pillow; jeton.py'de pynacl). Actions'ta `SIRLAR=${{ toJSON(secrets) }}` ile secret'lar gelir.
  - `uret.py` LLM planı → `motor.py` (Sprite Atölye Modal motoru, `/is/generate` kuyruğu) → `medya.py` (Pillow, ffmpeg) → `veri/gonderiler/<id>.json`
  - `arastir.py`: üretimden önce (günde 1) hesabın kendi en iyi/zayıf gönderileri, hashtag top_media (izin varsa), benzer hesaplar (business_discovery; `ilham_hesaplar` + LLM önerip API ile doğrulananlar), Google/YouTube otomatik tamamlama, YouTube son 30 gün popüler (YOUTUBE_ANAHTAR varsa), Google Trends TR gündemi → LLM strateji → `veri/strateji/<ad>.json`; `uret.py` istemine eklenir. Varsayılan `insan_yok`: görsellerde yüz/kişi yok (gerçek kişiye benzemesin).
  - Reels müziği `muzik.py`: önce ACE-Step 1.5 (MIT, ticari serbest; `muzik/app.py` Modal'da, `muzik.yml` kurar, MODAL_TOKEN_* gerekir), olmazsa numpy ile kod bestesi (telifsiz; `tasavvuf` ruhu: ney sentezi + Hicaz + bendir). Hesapta `muzik_tarzi` (ör. "tasavvufi, ney ağırlıklı") → `uret.muzik_tarifi` ACE tarifine sabit tasavvuf/ney tarifi ekler. Hazır/telifli parça ASLA kullanma. Instagram'ın müzik kütüphanesi API'den eklenemez.
  - Müzik kütüphanesi: GİZLİ repo `<sahip>/instaotomat-muzik`, klasör `kutuphane/` (Pixabay vb. dosyalar herkese açık repoya KONMAZ). Uygulama Üret sayfasından yükler/dinler/siler; `muzik.kutuphaneden` GH_PAT ile indirir, rastgele bölüm keser, son 5'i tekrarlamaz. Sıra: kütüphane (hesapta `kutuphane: false` değilse) → ACE-Step → kod bestesi.
  - `ayet.py`: Kur'an ayetlerinin metni/meali LLM'e ASLA yazdırılmaz. LLM yalnızca `ayet: "sure:ayet"` seçer; Arapça + Diyanet meali api.alquran.cloud'dan birebir alınır, doğrulanamazsa gönderi üretilmez.
  - `paylas.py` resmi Instagram API — `instagram.py`. Varsayılan **Unified Login** (graph.facebook.com v27.0, süresiz SUAT, kimlik `/me/assigned_instagram_accounts`); hesapta `giris: instagram` ise eski graph.instagram.com yolu. Meta yeni uygulamalarda Instagram Login'i kapattı (Ara 2026).
  - `baglan.py` + `baglan.yml`: uygulamadaki "Instagram ile bağlan" → Meta OAuth (config_id, redirect = Pages adresi) → `?code` web'e döner → kod token'a çevrilir (META_UYGULAMA = App secret, ya da app_id|app_secret; Explorer'daki App Token DEĞİL) → GH_PAT ile IG_<AD> secret'ına yazılır. Token'ları asla repoya yazma (şifreli bile).
  - `yorum.py` → `veri/yorumlar.json`; `jeton.py` token yenileme → `veri/token_durumu.json`
  - `kaydet.sh` commit + pull --rebase + push; medya değiştiyse pages.yml'yi dispatch eder (GITHUB_TOKEN push'u workflow tetiklemez)
- Uygulama bulut işlerini **workflow_dispatch ile başlatmaz** (GitHub her seferinde onay bekletiyor): `istekler/<zaman>-<iş>.json` yazar → `istek.yml` (push) → `bulut/istek.py` sırayla işler ve dosyayı siler.
- `www/` uygulama (web + Capacitor APK). Saf ES modülleri, derleme yok. Veriyi GitHub contents API ile okur/yazar.
- Gönderi durumları: taslak → onayli → paylasildi | hata | reddedildi. Zamanlar `+03:00` ISO.

## Kurallar
- Başka profillere otomatik beğeni/yorum/takip ekleme (Instagram kurallarına aykırı, hesap kapanır).
- Instagram medyayı herkese açık URL'den çeker: Pages (`site_url`) + `medya/`. Paylaşmadan önce URL HEAD ile kontrol edilir.
- Değişiklikten sonra: `python3 -m unittest discover test` ve `npm run check`.
