import { GitHub } from './github.js';

const VARSAYILAN_REPO = 'malisah61/instaotomat';
const GUNLER = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];
const TUR_AD = { gorsel: 'Görsel', carousel: 'Carousel', reels: 'Reels' };
const DURUM = {
  taslak: ['Taslak', ''], onayli: ['Onaylı', 'iyi'], paylasildi: ['Paylaşıldı', 'iyi'],
  hata: ['Hata', 'kotu'], reddedildi: ['Reddedildi', 'kotu'],
};

const durum = {
  sayfa: 'taslaklar',
  gh: null,
  hesaplar: [],
  gonderiler: [],
  yorumlar: {},
  tokenDurumu: {},
  secretler: null,
  ayar: {},
};

const $ = (s, kok = document) => kok.querySelector(s);
const kacis = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const icerik = () => $('#icerik');

function bildir(metin, sure = 3500) {
  const b = $('#bildirim');
  b.textContent = metin;
  b.hidden = false;
  clearTimeout(bildir.z);
  bildir.z = setTimeout(() => (b.hidden = true), sure);
}

async function is(dugme, fn) {
  const eski = dugme?.textContent;
  if (dugme) { dugme.disabled = true; dugme.textContent = '…'; }
  try {
    await fn();
  } catch (e) {
    console.error(e);
    bildir('Olmadı: ' + e.message, 7000);
  } finally {
    if (dugme) { dugme.disabled = false; dugme.textContent = eski; }
  }
}

function zamanYaz(iso) {
  if (!iso) return 'zamansız';
  const z = new Date(iso);
  return z.toLocaleString('tr-TR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

// datetime-local girişi Türkiye saatiyle çalışır
function yerelGiris(iso) {
  if (!iso) return '';
  const z = new Date(new Date(iso).getTime() + 3 * 3600_000);
  return z.toISOString().slice(0, 16);
}
const girisIso = (v) => (v ? `${v}:00+03:00` : '');

// ---------------- veri ----------------

async function yukle() {
  const gh = durum.gh;
  const [h, y, t, dosyalar, a] = await Promise.all([
    gh.jsonOku('veri/hesaplar.json', { hesaplar: [] }),
    gh.jsonOku('veri/yorumlar.json', {}),
    gh.jsonOku('veri/token_durumu.json', {}),
    gh.liste('veri/gonderiler'),
    gh.jsonOku('veri/ayar.json', {}),
  ]);
  durum.ayar = a.veri || {};
  durum.hesaplar = h.veri?.hesaplar || [];
  durum.yorumlar = y.veri || {};
  durum.tokenDurumu = t.veri || {};
  const son = dosyalar.filter((d) => d.name.endsWith('.json')).sort((a, b) => a.name.localeCompare(b.name)).slice(-80);
  // Değişmeyen gönderiler (aynı sha) önbellekten gelir; yalnızca yeni/değişenler indirilir
  const eski = Object.fromEntries((durum.gonderiler || []).filter((g) => g._sha).map((g) => [g._sha, g]));
  const gonderiler = await Promise.all(son.map((d) => eski[d.sha] || gh.jsonOku(`veri/gonderiler/${d.name}`)
    .then((r) => r.veri && { ...r.veri, _sha: d.sha }).catch(() => null)));
  durum.gonderiler = gonderiler.filter(Boolean);
  durum.secretler = await gh.secretler();
  onbellekYaz();
}

const ONBELLEK = 'instaotomat_onbellek';
function onbellekYaz() {
  try {
    const { hesaplar, gonderiler, yorumlar, tokenDurumu, ayar, secretler } = durum;
    localStorage.setItem(ONBELLEK, JSON.stringify({ hesaplar, gonderiler, yorumlar, tokenDurumu, ayar, secretler }));
  } catch { /* yer yoksa önbelleksiz devam */ }
}
function onbellekOku() {
  try {
    const d = JSON.parse(localStorage.getItem(ONBELLEK) || 'null');
    if (d) Object.assign(durum, d);
    return !!d;
  } catch {
    return false;
  }
}
const yaziyorMu = () => ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName) || !!$('#h-form');

const gonderiYolu = (id) => `veri/gonderiler/${id}.json`;

async function gonderiGuncelle(id, alanlar, mesaj) {
  const yeni = await durum.gh.guncelle(gonderiYolu(id), (g) => ({ ...g, ...alanlar }), mesaj);
  const i = durum.gonderiler.findIndex((g) => g.id === id);
  if (i >= 0) durum.gonderiler[i] = yeni;
}

// ---------------- sayfalar ----------------

function medyaHtml(g) {
  if (g.medya_silindi) return '<p class="kucuk">Medya arşivden kaldırıldı.</p>';
  if (g.video) {
    return `<div class="medya"><video src="${durum.gh.ham(g.video)}" controls playsinline preload="metadata"
      poster="${g.gorseller?.[0] ? durum.gh.ham(g.gorseller[0]) : ''}"></video></div>`;
  }
  return `<div class="medya">${(g.gorseller || []).map((p) => `<img loading="lazy" src="${durum.gh.ham(p)}" alt="">`).join('')}</div>`;
}

function rozet(d) {
  const [ad, sinif] = DURUM[d] || [d, ''];
  return `<span class="rozet ${sinif}">${ad}</span>`;
}

function hesapAdi(ad) {
  const h = durum.hesaplar.find((x) => x.ad === ad);
  return h?.kullanici || ad;
}

function gonderiKarti(g, duzenlenebilir) {
  return `<div class="kart" data-id="${g.id}">
    <div class="ust"><span><b>${kacis(hesapAdi(g.hesap))}</b> · ${TUR_AD[g.tur] || g.tur}</span>${rozet(g.durum)}</div>
    ${medyaHtml(g)}
    ${g.ayet ? `<p class="kucuk">📖 ${kacis(g.ayet.kaynak)} · metin ve meal doğrulanmış kaynaktan</p>` : ''}
    ${g.muzik ? `<p class="kucuk">🎵 ${kacis(g.muzik.kaynak)}${g.muzik.tarif ? ' — ' + kacis(g.muzik.tarif) : ''}</p>` : ''}
    ${g.hata ? `<p class="kucuk" style="color:var(--kotu)">${kacis(g.hata)}</p>` : ''}
    ${duzenlenebilir ? `
      <label>Açıklama</label><textarea class="metin">${kacis(g.metin)}</textarea>
      <label>Paylaşım zamanı</label><input type="datetime-local" class="zaman" value="${yerelGiris(g.zaman)}">
      <div class="satir">
        <button class="d ana onayla">Onayla</button>
        <button class="d simdi">Şimdi paylaş</button>
        <button class="d kotu reddet">Sil</button>
      </div>`
    : `<p class="not" style="white-space:pre-wrap">${kacis((g.metin || '').slice(0, 280))}${(g.metin || '').length > 280 ? '…' : ''}</p>
       <div class="ust" style="margin:0"><span>${zamanYaz(g.paylasim_zamani || g.zaman)}</span>
       ${g.link ? `<a href="${kacis(g.link)}" target="_blank">Instagram'da aç</a>` : g.durum === 'onayli' ? '<button class="d geri">Taslağa al</button>' : ''}</div>`}
  </div>`;
}

function taslaklar() {
  const liste = durum.gonderiler.filter((g) => g.durum === 'taslak' || g.durum === 'hata')
    .sort((a, b) => (a.zaman || '9').localeCompare(b.zaman || '9'));
  if (!durum.hesaplar.length) return kurulumYonlendir();
  icerik().innerHTML = liste.length
    ? `<p class="not">${liste.length} taslak onay bekliyor. Onayladıkların zamanı gelince paylaşılır.</p>${liste.map((g) => gonderiKarti(g, true)).join('')}`
    : `<div class="bos">Bekleyen taslak yok.<br><br><button class="d ana" data-git="uret">İçerik üret</button></div>`;

  icerik().querySelectorAll('.kart[data-id]').forEach((k) => {
    const id = k.dataset.id;
    const alanlar = () => ({ metin: $('.metin', k).value, zaman: girisIso($('.zaman', k).value) });
    $('.onayla', k).onclick = (e) => is(e.target, async () => {
      const a = alanlar();
      if (!a.zaman) throw new Error('Önce paylaşım zamanı seç');
      await gonderiGuncelle(id, { ...a, durum: 'onayli', hata: '', deneme: 0 }, 'Gönderi onaylandı');
      bildir(`Onaylandı — ${zamanYaz(a.zaman)} paylaşılacak`);
      ciz();
    });
    $('.simdi', k).onclick = (e) => is(e.target, async () => {
      if (!confirm('Bu gönderi hemen Instagram\'a paylaşılsın mı?')) return;
      await gonderiGuncelle(id, { ...alanlar(), durum: 'onayli', hata: '', deneme: 0 }, 'Hemen paylaş');
      await durum.gh.isIste('paylas', { id });
      bildir('Paylaşım başladı, 1-3 dakika içinde Instagram\'da olur.', 6000);
      ciz();
    });
    $('.reddet', k).onclick = (e) => is(e.target, async () => {
      if (!confirm('Taslak silinsin mi?')) return;
      await gonderiGuncelle(id, { durum: 'reddedildi' }, 'Taslak silindi');
      ciz();
    });
  });
}

function takvim() {
  const liste = durum.gonderiler.filter((g) => ['onayli', 'paylasildi'].includes(g.durum))
    .sort((a, b) => (b.paylasim_zamani || b.zaman || '').localeCompare(a.paylasim_zamani || a.zaman || ''));
  const bekleyen = liste.filter((g) => g.durum === 'onayli').reverse();
  const giden = liste.filter((g) => g.durum === 'paylasildi');
  icerik().innerHTML = `
    <h2>Sırada (${bekleyen.length})</h2>
    ${bekleyen.map((g) => gonderiKarti(g, false)).join('') || '<p class="not">Onaylı gönderi yok.</p>'}
    <h2>Paylaşılanlar</h2>
    ${giden.slice(0, 20).map((g) => gonderiKarti(g, false)).join('') || '<p class="not">Henüz paylaşım yok.</p>'}`;
  icerik().querySelectorAll('.geri').forEach((b) => {
    b.onclick = () => is(b, async () => {
      await gonderiGuncelle(b.closest('.kart').dataset.id, { durum: 'taslak' }, 'Taslağa alındı');
      ciz();
    });
  });
}

function uret() {
  if (!durum.hesaplar.length) return kurulumYonlendir();
  icerik().innerHTML = `
    <div class="kart">
      <label>Hesap</label>
      <select id="u-hesap"><option value="">Tüm hesaplar</option>
        ${durum.hesaplar.map((h) => `<option value="${kacis(h.ad)}">${kacis(h.kullanici || h.ad)}</option>`).join('')}</select>
      <label>Tür</label>
      <select id="u-tur"><option value="karisik">Karışık</option><option value="gorsel">Görsel</option>
        <option value="carousel">Carousel (kaydırmalı)</option><option value="reels">Reels</option></select>
      <label>Kaç gönderi</label>
      <select id="u-adet"><option value="0">Boş saatleri doldur</option>
        ${[1, 2, 3, 4, 5, 6].map((n) => `<option>${n}</option>`).join('')}</select>
      <label>Özel konu (isteğe bağlı)</label>
      <input id="u-konu" placeholder="Hafta sonu kahvaltı kampanyası">
      <div class="satir"><button class="d ana" id="u-basla">Üretmeye başla</button></div>
      <p class="not">Yapay zekâ fikirleri ve metinleri yazar, görseller Sprite Atölye'de çizilir, Reels videosu otomatik kurgulanır.
      Gönderi başına 2-6 dakika sürer. Bitince Taslaklar'a düşer. Her gece 03:00'te boş saatler için kendiliğinden de üretir.</p>
    </div>
    <h2>Müzik kütüphanesi</h2>
    <div id="kutuphane" class="kart"><p class="not">Yükleniyor…</p></div>
    <h2>İçerik stratejisi</h2>
    <div id="strateji" class="kart"><p class="not">Yükleniyor…</p></div>
    <h2>Son iş sonucu</h2><div id="son-is" class="kart"><p class="not">Yükleniyor…</p></div>
    <h2>Son bulut işleri</h2><div id="isler" class="kart"><p class="not">Yükleniyor…</p></div>`;
  kutuphaneGoster();
  $('#u-hesap').onchange = stratejiGoster;
  stratejiGoster();
  $('#u-basla').onclick = (e) => is(e.target, async () => {
    await durum.gh.isIste('uret', {
      hesap: $('#u-hesap').value, tur: $('#u-tur').value, adet: $('#u-adet').value, konu: $('#u-konu').value.trim(),
    });
    bildir('Üretim başladı. Bitince Taslaklar\'da görünecek.', 6000);
    setTimeout(isleriGoster, 3000);
  });
  isleriGoster();
}

const MUZIK_REPO = 'instaotomat-muzik';
const MUZIK_KLASOR = 'kutuphane';

function muzikGh() {
  return new GitHub(durum.gh.token, `${durum.gh.repo.split('/')[0]}/${MUZIK_REPO}`);
}

async function kutuphaneGoster() {
  const kutu = $('#kutuphane');
  if (!kutu) return;
  const mg = muzikGh();
  let repoVar = true;
  let dosyalar = [];
  try {
    await mg.istek('');
    dosyalar = (await mg.liste(MUZIK_KLASOR)).filter((d) => d.type === 'file' && /\.(mp3|wav|m4a|aac|ogg|flac|opus)$/i.test(d.name));
  } catch (e) {
    if (e.durum === 404) repoVar = false; else return (kutu.innerHTML = `<p class="not">Okunamadı: ${kacis(e.message)}</p>`);
  }
  if (!repoVar) {
    kutu.innerHTML = `<p class="not">Kütüphane için önce GitHub'da <b>gizli (Private)</b> bir repo aç: adı <code>${MUZIK_REPO}</code>.
      Pixabay gibi sitelerden indirilen müzikler herkese açık yerde dağıtılamadığı için gizli olmalı.</p>
      <div class="satir"><a class="d" style="text-align:center;text-decoration:none" href="https://github.com/new?name=${MUZIK_REPO}&visibility=private" target="_blank">Gizli repoyu aç</a>
      <button class="d" id="k-yenile">Açtım, yenile</button></div>`;
    $('#k-yenile').onclick = kutuphaneGoster;
    return;
  }
  kutu.innerHTML = `<p class="not">Reels'ler müziği önce buradan seçer (rastgele parça, rastgele bölüm; son kullanılanları tekrarlamaz).
      Boşsa yapay zekâ besteler. Yalnızca kullanım izni olan müzik yükle (ör. Pixabay, kendi kaydın).</p>
    ${dosyalar.map((d) => `<div class="ust" data-yol="${kacis(d.path)}" data-sha="${d.sha}">
        <span>🎵 ${kacis(d.name)} <span class="kucuk">${(d.size / 1048576).toFixed(1)} MB</span></span>
        <span><button class="d k-dinle" style="padding:4px 10px">▶</button> <button class="d kotu k-sil" style="padding:4px 10px">Sil</button></span></div>`).join('')
      || '<p class="not">Henüz müzik yok.</p>'}
    <audio id="k-oynat" controls style="width:100%;display:none;margin-top:8px"></audio>
    <label class="d ana" style="display:block;text-align:center;margin-top:10px">Müzik yükle
      <input type="file" id="k-dosya" accept="audio/*" multiple style="display:none"></label>`;
  kutu.querySelectorAll('.k-dinle').forEach((b) => {
    b.onclick = () => is(b, async () => {
      const a = $('#k-oynat');
      a.src = URL.createObjectURL(await mg.blob(b.closest('[data-yol]').dataset.yol));
      a.style.display = 'block';
      a.play();
    });
  });
  kutu.querySelectorAll('.k-sil').forEach((b) => {
    b.onclick = () => is(b, async () => {
      const el = b.closest('[data-yol]');
      if (!confirm('Bu müzik kütüphaneden silinsin mi?')) return;
      await mg.istek(`contents/${el.dataset.yol}`, { method: 'DELETE', body: JSON.stringify({ message: 'Müzik silindi', sha: el.dataset.sha, branch: 'main' }) });
      kutuphaneGoster();
    });
  });
  $('#k-dosya').onchange = async (e) => {
    const liste = [...e.target.files];
    for (const f of liste) {
      if (f.size > 25 * 1048576) { bildir(`${f.name}: 25 MB'tan büyük, atlandı`); continue; }
      bildir(`Yükleniyor: ${f.name}`, 60000);
      const b64 = await new Promise((ok, hata) => {
        const r = new FileReader();
        r.onload = () => ok(String(r.result).split(',')[1]);
        r.onerror = hata;
        r.readAsDataURL(f);
      });
      const ad = f.name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase() || `muzik-${Date.now()}.mp3`;
      try {
        await mg.dosyaYaz(`${MUZIK_KLASOR}/${ad}`, b64, `Müzik eklendi: ${ad}`);
      } catch (err) {
        bildir(`${f.name} yüklenemedi: ${err.message}`, 8000);
      }
    }
    bildir(`${liste.length} dosya işlendi`);
    kutuphaneGoster();
  };
}

async function stratejiGoster() {
  const kutu = $('#strateji');
  if (!kutu) return;
  const ad = $('#u-hesap').value || durum.hesaplar[0]?.ad;
  if (!ad) return (kutu.innerHTML = '<p class="not">Hesap yok.</p>');
  const { veri } = await durum.gh.jsonOku(`veri/strateji/${ad}.json`).catch(() => ({ veri: null }));
  const st = veri?.strateji || {};
  const oge = (x) => {
    if (typeof x !== 'object' || !x) return kacis(x);
    const tarih = x.tarih ? `<b>${kacis(x.tarih)}</b> ` : '';
    const baslik = x.gun || x.fikir || x.tema || '';
    const ek = x.gun ? x.fikir : x.veri ? `<span class="kucuk">(${kacis(x.veri)})</span>` : '';
    return `${tarih}${kacis(baslik)}${ek ? ' — ' + (x.gun ? kacis(ek) : ek) : ''}`;
  };
  const liste = (v) => (Array.isArray(v) ? v : v ? [v] : []).map((x) => `<li>${oge(x)}</li>`).join('');
  const et = st.etiketler && typeof st.etiketler === 'object' ? Object.values(st.etiketler).flat().join(' ') : '';
  kutu.innerHTML = `<div class="ust"><b style="color:var(--yazi)">${kacis(hesapAdi(ad))}</b>
      <span class="kucuk">${veri ? zamanYaz(veri.zaman) : 'henüz araştırılmadı'}</span></div>
    ${veri ? `<p class="not">${kacis(st.ozet || '')}</p>
      ${st.temalar ? `<b class="kucuk">En iyi temalar</b><ul class="not">${liste(st.temalar)}</ul>` : ''}
      ${st.kancalar ? `<b class="kucuk">Açılış kalıpları</b><ul class="not">${liste(st.kancalar)}</ul>` : ''}
      ${st.ozel_gunler?.length ? `<b class="kucuk">Yaklaşan özel günler</b><ul class="not">${liste(st.ozel_gunler)}</ul>` : ''}
      ${st.trend_fikirler ? `<b class="kucuk">Gerçek trendlerden fikirler</b><ul class="not">${liste(st.trend_fikirler)}</ul>` : ''}
      ${et ? `<p class="kucuk">${kacis(et)}</p>` : ''}
      ${veri.kaynaklar ? `<details><summary class="kucuk">Araştırılan veriler</summary>
        ${[['Google / YouTube aramaları', veri.kaynaklar.aramalar], ['YouTube popüler videolar', veri.kaynaklar.youtube],
           ['Benzer hesapların en iyi gönderileri', veri.kaynaklar.rakipler], ['Kendi gönderilerin', veri.kaynaklar.kendi],
           ['Popüler hashtag gönderileri', veri.kaynaklar.hashtag], ['Türkiye gündemi', (veri.kaynaklar.gundem || []).join(' · ')]]
          .filter(([, v]) => v).map(([b, v]) => `<b class="kucuk">${b}</b><pre style="white-space:pre-wrap;font-size:12px;margin:4px 0 10px">${kacis(v)}</pre>`).join('')}
      </details>` : ''}` : '<p class="not">Her üretimden önce otomatik araştırılır: hesabının en çok etkileşim alan gönderileri, ilgili hashtag\'lerde popüler içerikler ve Türkiye gündemi.</p>'}
    <div class="satir"><button class="d" id="s-yenile">Şimdi araştır</button></div>`;
  $('#s-yenile').onclick = (e) => is(e.target, async () => {
    await durum.gh.isIste('arastir', { hesap: ad });
    bildir('Araştırma başladı, 1-2 dakika sonra yenile.');
  });
}

async function isleriGoster() {
  const kutu = $('#isler');
  if (!kutu) return;
  durum.gh.jsonOku('veri/son_is.json').then(({ veri: d }) => {
    const k = $('#son-is');
    if (!k) return;
    k.innerHTML = d ? `<div class="ust"><span>${d.basarili ? '✅' : '❌'} ${kacis(d.is)}</span><span class="kucuk">${zamanYaz(d.zaman)}</span></div>
      <pre style="white-space:pre-wrap;font-size:12px;margin:0;max-height:260px;overflow:auto">${kacis(d.cikti || '')}</pre>` : '<p class="not">Henüz yok.</p>';
  }).catch(() => {});
  try {
    const isler = await durum.gh.sonCalismalar(10);
    const ikon = (r) => (r.status !== 'completed' ? '⏳' : r.conclusion === 'success' ? '✅' : '❌');
    kutu.innerHTML = isler.map((r) => `<div class="ust"><span>${ikon(r)} ${kacis(r.display_title || r.name)}</span>
      <a href="${r.html_url}" target="_blank" class="kucuk">${zamanYaz(r.created_at)}</a></div>`).join('') || '<p class="not">Henüz iş yok.</p>';
  } catch (e) {
    kutu.innerHTML = `<p class="not">İşler okunamadı: ${kacis(e.message)}</p>`;
  }
}

function yorumlar() {
  const bekleyen = Object.entries(durum.yorumlar).filter(([, y]) => y.durum === 'bekliyor' || y.durum === 'hata')
    .sort((a, b) => (b[1].zaman || '').localeCompare(a[1].zaman || ''));
  icerik().innerHTML = `
    <div class="satir" style="margin:0 0 12px"><button class="d" id="y-kontrol">Yorumları şimdi kontrol et</button></div>
    ${bekleyen.map(([id, y]) => `<div class="kart" data-id="${kacis(id)}">
      <div class="ust"><span><b>${kacis(hesapAdi(y.hesap))}</b> · ${zamanYaz(y.zaman)}</span>${y.durum === 'hata' ? rozet('hata') : ''}</div>
      <p class="kucuk">${kacis(y.medya_ozet.slice(0, 70))}…</p>
      <div class="yorum-metni"><b>@${kacis(y.kullanici)}</b> ${kacis(y.metin)}</div>
      <label>Cevap</label><textarea class="cevap" style="min-height:70px">${kacis(y.taslak)}</textarea>
      <div class="satir"><button class="d ana gonder">Gönder</button><button class="d yoksay">Yoksay</button></div>
    </div>`).join('') || '<div class="bos">Cevap bekleyen yorum yok.</div>'}
    <p class="not">Onayladığın cevaplar en geç bir saat içinde gönderilir (saatte bir kontrol).</p>`;

  $('#y-kontrol').onclick = (e) => is(e.target, async () => {
    await durum.gh.isIste('yorum');
    bildir('Kontrol başladı, birkaç dakika sonra yenile.');
  });
  const yaz = (id, alanlar, mesaj) => durum.gh.guncelle('veri/yorumlar.json', (k) => {
    k[id] = { ...k[id], ...alanlar };
    return k;
  }, mesaj, {}).then((k) => (durum.yorumlar = k));
  icerik().querySelectorAll('.kart[data-id]').forEach((k) => {
    const id = k.dataset.id;
    $('.gonder', k).onclick = (e) => is(e.target, async () => {
      const cevap = $('.cevap', k).value.trim();
      if (!cevap) throw new Error('Cevap boş');
      await yaz(id, { taslak: cevap, durum: 'onayli' }, 'Yorum cevabı onaylandı');
      await durum.gh.isIste('yorum').catch(() => {});
      bildir('Cevap gönderiliyor.');
      ciz();
    });
    $('.yoksay', k).onclick = (e) => is(e.target, async () => {
      await yaz(id, { durum: 'yoksay' }, 'Yorum yoksayıldı');
      ciz();
    });
  });
}

const STILLER = { other: 'Gerçekçi fotoğraf', cartoon: 'Çizgi film', chibi: 'Sevimli (chibi)', dark: 'Karanlık fantastik', pixel: 'Pixel art' };
const sirAdi = (ad) => 'IG_' + ad.toUpperCase().replace(/[^A-Z0-9]/g, '_');

function hesapFormu(h = {}) {
  const gunler = h.gunler || [0, 1, 2, 3, 4, 5, 6];
  return `<div class="kart" id="h-form">
    <h2 style="margin-top:0">${h.ad ? 'Hesabı düzenle' : 'Yeni hesap'}</h2>
    <label>Kısa ad (küçük harf, Türkçe karaktersiz)</label>
    <input id="h-ad" value="${kacis(h.ad)}" ${h.ad ? 'disabled' : ''} placeholder="kafe">
    <label>Instagram kullanıcı adı</label><input id="h-kullanici" value="${kacis(h.kullanici)}" placeholder="@trabzonkafe">
    <label>Hesap ne hakkında?</label>
    <textarea id="h-konu" style="min-height:70px" placeholder="Trabzon'da deniz manzaralı bir kafe: kahvaltı, Türk kahvesi, tatlılar">${kacis(h.konu)}</textarea>
    <label>Hedef kitle</label><input id="h-hedef" value="${kacis(h.hedef)}" placeholder="Trabzonlu gençler ve turistler">
    <label>Ses tonu</label><input id="h-ton" value="${kacis(h.ton || 'samimi')}">
    <label>İlham hesapları — bu konuda beğendiğin popüler hesaplar (virgülle, isteğe bağlı)</label>
    <input id="h-ilham" value="${kacis(h.ilham_hesaplar)}" placeholder="@hesap1, @hesap2">
    <label>Yorum cevapları için bilgiler (adres, saatler, fiyatlar…)</label>
    <textarea id="h-bilgiler" style="min-height:60px">${kacis(h.bilgiler)}</textarea>
    <label>Görsel tarzı</label>
    <select id="h-stil">${Object.entries(STILLER).map(([k, v]) => `<option value="${k}" ${h.stil === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
    <label>Reels süresi (saniye)</label>
    <input id="h-sure" type="number" min="10" max="60" step="5" value="${kacis(h.reels_sure || 30)}">
    <label>Reels müzik tarzı (isteğe bağlı)</label>
    <input id="h-muzik" value="${kacis(h.muzik_tarzi)}" placeholder="tasavvufi, ney ağırlıklı  /  lo-fi piyano  /  akustik gitar">
    <label>Paylaşım saatleri (virgülle)</label><input id="h-saatler" value="${kacis((h.saatler || ['12:30', '20:00']).join(', '))}">
    <label>Paylaşım günleri</label>
    <div class="gunler">${GUNLER.map((g, i) => `<label><input type="checkbox" value="${i}" ${gunler.includes(i) ? 'checked' : ''}>${g}</label>`).join('')}</div>
    <label>Reels oranı: <b id="h-oran-yaz">${Math.round((h.reels_orani ?? 0.3) * 100)}%</b></label>
    <input id="h-oran" type="range" min="0" max="100" step="10" value="${Math.round((h.reels_orani ?? 0.3) * 100)}">
    <div class="onay"><input type="checkbox" id="h-kutuphane" ${h.kutuphane === false ? '' : 'checked'}><label for="h-kutuphane" style="margin:0">Reels'te önce müzik kütüphanesini kullan</label></div>
    <div class="onay"><input type="checkbox" id="h-insan" ${h.insan_yok === false ? '' : 'checked'}><label for="h-insan" style="margin:0">Görsellerde insan yüzü olmasın (önerilir)</label></div>
    <div class="onay"><input type="checkbox" id="h-oto-p" ${h.otomatik_paylas ? 'checked' : ''}><label for="h-oto-p" style="margin:0">Taslakları onay beklemeden paylaş</label></div>
    <div class="onay"><input type="checkbox" id="h-oto-c" ${h.otomatik_cevap ? 'checked' : ''}><label for="h-oto-c" style="margin:0">Yorumlara onay beklemeden cevap ver</label></div>
    <div class="satir"><button class="d ana" id="h-kaydet">Kaydet</button>${h.ad ? '<button class="d kotu" id="h-sil">Sil</button>' : ''}<button class="d" id="h-vazgec">Vazgeç</button></div>
  </div>`;
}

function hesaplar() {
  const sir = durum.secretler;
  icerik().innerHTML = `
    ${durum.hesaplar.map((h) => {
      const td = durum.tokenDurumu[h.ad];
      const var_ = (sir ? sir.includes(sirAdi(h.ad)) : null) || td?.durum === 'tamam' || null;
      const tokenRozet = var_ === null && sir ? '<span class="rozet kotu">Bağlı değil</span>'
        : td?.durum === 'hata' ? '<span class="rozet kotu">Token hatalı</span>'
        : td?.durum === 'elle' ? '<span class="rozet uyari">Token yenilenmeli</span>'
        : '<span class="rozet iyi">Bağlı</span>';
      return `<div class="kart" data-ad="${kacis(h.ad)}">
        <div class="ust"><b style="color:var(--yazi);font-size:15px">${kacis(h.kullanici || h.ad)}</b>${tokenRozet}</div>
        <p class="not">${kacis(h.konu)}</p>
        <p class="kucuk">Saatler: ${kacis((h.saatler || []).join(', '))} · ${STILLER[h.stil] || 'Gerçekçi'} · Secret adı: <code>${sirAdi(h.ad)}</code></p>
        ${td?.hata ? `<p class="kucuk" style="color:var(--kotu)">${kacis(td.hata)}</p>` : ''}
        <div class="satir">${var_ ? '' : '<button class="d ana bagla">Instagram ile bağlan</button>'}<button class="d duzenle">Düzenle</button></div>
      </div>`;
    }).join('')}
    <div id="form-yeri"></div>
    <div class="satir"><button class="d ana" id="h-yeni">+ Hesap ekle</button></div>
    ${kurulumRehberi()}
    <div class="kart"><h2 style="margin-top:0">Uygulama ayarı</h2>
      <p class="not">Repo: <code>${kacis(durum.gh.repo)}</code></p>
      <div class="satir"><button class="d kotu" id="cikis">GitHub token'ını değiştir</button></div></div>`;

  const formAc = (h) => {
    $('#form-yeri').innerHTML = hesapFormu(h);
    $('#h-form').scrollIntoView({ behavior: 'smooth' });
    $('#h-oran').oninput = (e) => ($('#h-oran-yaz').textContent = e.target.value + '%');
    $('#h-vazgec').onclick = () => ($('#form-yeri').innerHTML = '');
    $('#h-kaydet').onclick = (e) => is(e.target, () => hesapKaydet(h));
    if (h?.ad) $('#h-sil').onclick = (e) => is(e.target, () => hesapSil(h.ad));
  };
  $('#h-yeni').onclick = () => formAc({});
  icerik().querySelectorAll('.kart[data-ad] .bagla').forEach((b) => {
    b.onclick = () => instagramaBaglan(b.closest('.kart').dataset.ad);
  });
  icerik().querySelectorAll('.kart[data-ad] .duzenle').forEach((b) => {
    b.onclick = () => formAc(durum.hesaplar.find((h) => h.ad === b.closest('.kart').dataset.ad));
  });
  $('#cikis').onclick = () => {
    localStorage.removeItem('gh_token');
    localStorage.removeItem(ONBELLEK);
    baslat();
  };
}

const SITE = 'https://malisah61.github.io/instaotomat/';

function instagramaBaglan(ad) {
  const { meta_app_id: uid, meta_config_id: cfg, ig_surum: v = 'v27.0' } = durum.ayar;
  if (!uid || !cfg) return bildir('Meta uygulama bilgileri (veri/ayar.json) eksik');
  const eksik = ['META_UYGULAMA', 'GH_PAT'].filter((s) => durum.secretler && !durum.secretler.includes(s));
  if (eksik.length) {
    alert(`Önce GitHub Secrets'a şunları ekle: ${eksik.join(', ')} (Hesaplar > Kurulum rehberi).`);
    return;
  }
  const q = new URLSearchParams({ client_id: uid, config_id: cfg, redirect_uri: SITE, response_type: 'code', state: ad });
  const url = `https://www.facebook.com/${v}/dialog/oauth?${q}`;
  // APK'da giriş tarayıcıda açılır, dönüş web sürümüne (github.io) gelir; orada bir kez GitHub token'ı istenir
  window.open(url, '_blank') || (location.href = url);
}

/** Meta girişinden dönüş: ?code=…&state=hesap → bağlama işini başlat */
async function girisDonusu() {
  const p = new URLSearchParams(location.search);
  const kod = p.get('code') || sessionStorage.getItem('ig_kod');
  const ad = p.get('state') || sessionStorage.getItem('ig_hesap');
  if (p.get('error')) {
    history.replaceState(null, '', location.pathname);
    bildir('Instagram bağlantısı iptal edildi: ' + (p.get('error_description') || p.get('error')), 8000);
    return;
  }
  if (!kod || !ad) return;
  if (!durum.gh) {  // önce GitHub girişi gerekiyor; kodu sakla
    sessionStorage.setItem('ig_kod', kod);
    sessionStorage.setItem('ig_hesap', ad);
    return;
  }
  sessionStorage.removeItem('ig_kod');
  sessionStorage.removeItem('ig_hesap');
  history.replaceState(null, '', location.pathname);
  try {
    await durum.gh.isIste('baglan', { hesap: ad, kod });
    bildir(`${ad} bağlanıyor… 1 dakika sonra yenile.`, 8000);
    durum.sayfa = 'hesaplar';
  } catch (e) {
    bildir('Bağlama başlatılamadı: ' + e.message, 8000);
  }
}

async function hesapKaydet(eski) {
  const ad = (eski.ad || $('#h-ad').value).trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9_-]{1,30}$/.test(ad)) throw new Error('Kısa ad: küçük harf, rakam, - ya da _ (2-31 karakter)');
  const saatler = $('#h-saatler').value.split(',').map((s) => s.trim()).filter(Boolean);
  if (!saatler.length || saatler.some((s) => !/^([01]\d|2[0-3]):[0-5]\d$/.test(s))) throw new Error('Saatleri 09:00, 19:30 biçiminde yaz');
  let kullanici = $('#h-kullanici').value.trim();
  if (kullanici && !kullanici.startsWith('@')) kullanici = '@' + kullanici;
  // Yalnızca formdaki alanlar; kayıtta sunucudaki güncel hesabın ÜSTÜNE yazılır (formda olmayan alanlar korunur)
  const hesap = {
    ad, kullanici, aktif: true,
    konu: $('#h-konu').value.trim(), hedef: $('#h-hedef').value.trim(), ton: $('#h-ton').value.trim(),
    bilgiler: $('#h-bilgiler').value.trim(), stil: $('#h-stil').value, saatler,
    gunler: [...document.querySelectorAll('.gunler input:checked')].map((i) => Number(i.value)),
    reels_orani: Number($('#h-oran').value) / 100,
    otomatik_paylas: $('#h-oto-p').checked, otomatik_cevap: $('#h-oto-c').checked,
    insan_yok: $('#h-insan').checked,
    kutuphane: $('#h-kutuphane').checked,
    ilham_hesaplar: $('#h-ilham').value.trim(),
    muzik_tarzi: $('#h-muzik').value.trim(),
    reels_sure: Math.max(10, Math.min(60, Number($('#h-sure').value) || 30)),
  };
  if (!hesap.konu) throw new Error('Hesabın ne hakkında olduğunu yaz — içerik buna göre üretilir');
  const d = await durum.gh.guncelle('veri/hesaplar.json', (v) => {
    const liste = v.hesaplar || [];
    if (!eski.ad && liste.some((h) => h.ad === ad)) throw new Error('Bu kısa ad zaten var');
    const i = liste.findIndex((h) => h.ad === ad);
    if (i >= 0) liste[i] = { ...liste[i], ...hesap }; else liste.push(hesap);
    return { hesaplar: liste };
  }, eski.ad ? `Hesap güncellendi: ${ad}` : `Hesap eklendi: ${ad}`, { hesaplar: [] });
  durum.hesaplar = d.hesaplar;
  bildir(eski.ad ? 'Kaydedildi' : `Eklendi. Şimdi GitHub'da ${sirAdi(ad)} secret'ını ekle (rehber aşağıda).`, 7000);
  ciz();
}

async function hesapSil(ad) {
  if (!confirm(`${ad} hesabı silinsin mi? (Instagram hesabına dokunulmaz)`)) return;
  const d = await durum.gh.guncelle('veri/hesaplar.json', (v) => ({ hesaplar: (v.hesaplar || []).filter((h) => h.ad !== ad) }),
    `Hesap silindi: ${ad}`, { hesaplar: [] });
  durum.hesaplar = d.hesaplar;
  ciz();
}

function kurulumRehberi() {
  const r = durum.gh.repo;
  const eksik = (ad) => (durum.secretler && !durum.secretler.includes(ad) ? ' <span class="rozet kotu">eksik</span>' : durum.secretler ? ' <span class="rozet iyi">tamam</span>' : '');
  return `<div class="kart"><h2 style="margin-top:0">Kurulum rehberi</h2><ol class="not">
    <li>Instagram hesabını <b>Profesyonel hesap</b> yap (Ayarlar → Hesap türü → İşletme ya da Üretici).</li>
    <li>developers.facebook.com'da uygulama oluştur ("Manage messaging &amp; content on Instagram") → Customize →
      <b>API setup with Unified login</b> → Create new configuration → redirect URL olarak <code>https://malisah61.github.io/instaotomat/</code> →
      2. adımda hesabını Instagram Tester yap, davetini kabul et → <b>Generate token</b> (bir kez gösterilir, hemen kopyala; süresi dolmaz).</li>
    <li><a href="https://github.com/${r}/settings/secrets/actions/new" target="_blank">GitHub → Secrets → New</a>:
      ad olarak hesap kartındaki <code>IG_…</code> adını, değer olarak token'ı yapıştır.</li>
    <li>Aynı yere bir kez: <code>LLM_ANAHTAR</code> (EVREN anahtarı)${eksik('LLM_ANAHTAR')} ve
      <code>SPRITE_KEY</code> (Sprite Atölye anahtarın)${eksik('SPRITE_KEY')} ve
      <code>META_UYGULAMA</code> (Meta → uygulaman → App settings → Basic → <b>App secret</b> → Show → kopyala)${eksik('META_UYGULAMA')} ve
      <code>GH_PAT</code> (uygulamaya girerken kullandığın GitHub token'ı)${eksik('GH_PAT')}.</li>
    <li>Reels müziği için (önerilir): <code>MODAL_TOKEN_ID</code>${eksik('MODAL_TOKEN_ID')} ve <code>MODAL_TOKEN_SECRET</code>${eksik('MODAL_TOKEN_SECRET')}
      — Sprite Atölye'de kullandığın Modal anahtarlarının aynısı. Eklenince yapay zekâ müzik motoru (ACE-Step) kendiliğinden kurulur;
      eklenmezse müzik kodla bestelenir (yine telifsiz).</li>
    <li>İsteğe bağlı: <code>YOUTUBE_ANAHTAR</code>${eksik('YOUTUBE_ANAHTAR')} — YouTube'da son 30 günün en çok izlenen videolarını araştırmak için
      (<a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank">Google Cloud</a> → YouTube Data API v3 → Etkinleştir → Kimlik bilgileri → API anahtarı; ücretsiz).</li>
    <li>Hesap kartındaki <b>Instagram ile bağlan</b>'a bas, Instagram hesabınla giriş yap.</li>
    <li><a href="https://github.com/${r}/settings/pages" target="_blank">Settings → Pages</a> → Source: <b>GitHub Actions</b> (Instagram görselleri buradan çeker).</li>
  </ol></div>`;
}

function kurulumYonlendir() {
  icerik().innerHTML = `<div class="bos">Önce bir Instagram hesabı ekle.<br><br><button class="d ana" data-git="hesaplar">Hesap ekle</button></div>`;
}

const SAYFALAR = { taslaklar, takvim, uret, yorumlar, hesaplar };

function ciz() {
  document.querySelectorAll('nav button').forEach((b) => b.classList.toggle('aktif', b.dataset.sayfa === durum.sayfa));
  SAYFALAR[durum.sayfa]();
  icerik().querySelectorAll('[data-git]').forEach((b) => (b.onclick = () => git(b.dataset.git)));
}

function git(sayfa) {
  durum.sayfa = sayfa;
  ciz();
  window.scrollTo(0, 0);
}

function girisEkrani(hata = '') {
  icerik().innerHTML = `<div class="kart">
    <h2 style="margin-top:0">Hoş geldin</h2>
    <p class="not">Bir kereye mahsus GitHub'a bağlanman gerekiyor:</p>
    <ol class="not">
      <li><a href="https://github.com/settings/tokens/new?scopes=repo,workflow&description=InstaOtomat&default_expires_at=none" target="_blank"><b>Bu bağlantıya</b></a> bas — her şey hazır doldurulmuş gelir.</li>
      <li>Sayfanın en altındaki yeşil <b>Generate token</b> düğmesine bas.</li>
      <li>Çıkan <code>ghp_…</code> ile başlayan yazıyı kopyala, aşağıya yapıştır.</li>
    </ol>
    <label>GitHub token</label>
    <div style="display:flex;gap:8px"><input id="g-token" type="password" placeholder="ghp_…" style="flex:1">
      <button class="d" id="g-yapistir" type="button">Yapıştır</button></div>
    <label>Repo</label><input id="g-repo" value="${kacis(localStorage.getItem('gh_repo') || VARSAYILAN_REPO)}">
    ${hata ? `<p class="kucuk" style="color:var(--kotu)">${kacis(hata)}</p>` : ''}
    <div class="satir"><button class="d ana" id="g-baglan">Bağlan</button></div>
  </div>`;
  $('#g-yapistir').onclick = async () => {
    try {
      $('#g-token').value = (await navigator.clipboard.readText()).trim();
    } catch {
      bildir('Panoya erişilemedi; kutuya basılı tutup Yapıştır de.');
    }
  };
  $('#g-baglan').onclick = (e) => is(e.target, async () => {
    const token = $('#g-token').value.trim();
    const repo = $('#g-repo').value.trim();
    if (!token) throw new Error('Token boş');
    const gh = new GitHub(token, repo);
    try {
      await gh.istek('');
    } catch (e) {
      if (e.durum === 404) throw new Error(`Token "${repo}" reposunu göremiyor. Bağlantıdaki hazır token'ı kullan (repo izni işaretli olmalı).`);
      if (e.durum === 401) throw new Error('Token geçersiz — tamamını kopyaladığından emin ol.');
      throw e;
    }
    localStorage.setItem('gh_token', token);
    localStorage.setItem('gh_repo', repo);
    await baslat();
  });
}

async function baslat() {
  const token = localStorage.getItem('gh_token');
  if (!token) {
    await girisDonusu();
    return girisEkrani();
  }
  durum.gh = new GitHub(token, localStorage.getItem('gh_repo') || VARSAYILAN_REPO);
  // Önce son görülen veriyi hemen göster, güncelini arkada çek
  if (onbellekOku()) {
    await girisDonusu();
    ciz();
    yukle().then(() => yaziyorMu() || ciz()).catch((e) => e.durum === 401 && (localStorage.removeItem('gh_token'), girisEkrani('Token geçersiz ya da süresi dolmuş.')));
    return;
  }
  icerik().innerHTML = '<div class="bos">Yükleniyor…</div>';
  try {
    await yukle();
  } catch (e) {
    if (e.durum === 401) {
      localStorage.removeItem('gh_token');
      return girisEkrani('Token geçersiz ya da süresi dolmuş.');
    }
    icerik().innerHTML = `<div class="bos">Veriler okunamadı: ${kacis(e.message)}</div>`;
    return;
  }
  if (!durum.hesaplar.length) durum.sayfa = 'hesaplar';
  await girisDonusu();
  ciz();
}

document.querySelectorAll('nav button').forEach((b) => (b.onclick = () => durum.gh && git(b.dataset.sayfa)));
$('#yenile').onclick = (e) => durum.gh && is(e.target, async () => {
  await yukle();
  ciz();
  bildir('Güncellendi');
});
baslat();
