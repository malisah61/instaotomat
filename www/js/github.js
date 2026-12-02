// GitHub REST API: veri dosyalarını okur/yazar, bulut görevlerini (workflow) başlatır.
const API = 'https://api.github.com';

export class GitHub {
  constructor(token, repo) {
    this.token = token;
    this.repo = repo;
  }

  async istek(yol, secenek = {}) {
    // Sonda "/" olursa GitHub 404 veriyor (repo bilgisi için yol boş)
    const r = await fetch(`${API}/repos/${this.repo}${yol ? '/' + yol : ''}`, {
      ...secenek,
      headers: {
        Authorization: `Bearer ${this.token}`,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        ...(secenek.body ? { 'Content-Type': 'application/json' } : {}),
      },
      cache: 'no-store',
    });
    if (!r.ok) {
      const metin = await r.text();
      const hata = new Error(`GitHub ${r.status}: ${metin.slice(0, 200)}`);
      hata.durum = r.status;
      throw hata;
    }
    return r.status === 204 ? null : r.json();
  }

  async jsonOku(yol, varsayilan = null) {
    try {
      const d = await this.istek(`contents/${yol}?ref=main`);
      return { veri: JSON.parse(b64Coz(d.content)), sha: d.sha };
    } catch (e) {
      if (e.durum === 404) return { veri: varsayilan, sha: null };
      throw e;
    }
  }

  async jsonYaz(yol, veri, sha, mesaj) {
    const govde = { message: mesaj, content: b64Yap(JSON.stringify(veri, null, 2) + '\n'), branch: 'main' };
    if (sha) govde.sha = sha;
    const d = await this.istek(`contents/${yol}`, { method: 'PUT', body: JSON.stringify(govde) });
    return d.content.sha;
  }

  /** Dosyayı oku → degistir(veri) → yaz. Bu arada bulut aynı dosyayı yazdıysa (409) baştan dener. */
  async guncelle(yol, degistir, mesaj, varsayilan = null) {
    for (let i = 0; i < 4; i++) {
      const { veri, sha } = await this.jsonOku(yol, varsayilan);
      const yeni = degistir(veri);
      if (yeni === undefined) return veri;
      try {
        await this.jsonYaz(yol, yeni, sha, mesaj);
        return yeni;
      } catch (e) {
        if (![409, 422].includes(e.durum) || i === 3) throw e;
        await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
      }
    }
  }

  /** İkili dosya yükler (base64 içerik). */
  async dosyaYaz(yol, b64, mesaj) {
    let sha;
    try {
      sha = (await this.istek(`contents/${yol}?ref=main`)).sha;
    } catch (e) {
      if (e.durum !== 404) throw e;
    }
    await this.istek(`contents/${yol}`, { method: 'PUT', body: JSON.stringify({ message: mesaj, content: b64, branch: 'main', ...(sha ? { sha } : {}) }) });
  }

  /** Dosyayı yetkili olarak indirir (gizli repo), Blob döner. */
  async blob(yol) {
    const r = await fetch(`${API}/repos/${this.repo}/contents/${yol}?ref=main`, {
      headers: { Authorization: `Bearer ${this.token}`, Accept: 'application/vnd.github.raw' }, cache: 'no-store',
    });
    if (!r.ok) throw new Error(`GitHub ${r.status}`);
    return r.blob();
  }

  async sil(yol, mesaj) {
    const { sha } = await this.jsonOku(yol);
    if (!sha) return;
    await this.istek(`contents/${yol}`, { method: 'DELETE', body: JSON.stringify({ message: mesaj, sha, branch: 'main' }) });
  }

  async liste(klasor) {
    try {
      return await this.istek(`contents/${klasor}?ref=main`);
    } catch (e) {
      if (e.durum === 404) return [];
      throw e;
    }
  }

  async calistir(workflow, girdiler = {}) {
    await this.istek(`actions/workflows/${workflow}/dispatches`, {
      method: 'POST',
      body: JSON.stringify({ ref: 'main', inputs: girdiler }),
    });
  }

  /** Bulut işi isteği: istekler/ klasörüne dosya yazar, istek.yml push ile çalışır (workflow_dispatch onay bekletiyor). */
  async isIste(is, girdiler = {}) {
    const ad = `${new Date().toISOString().replace(/[:.]/g, '-')}-${is}-${Math.random().toString(36).slice(2, 6)}.json`;
    await this.jsonYaz(`istekler/${ad}`, { is, girdiler, zaman: new Date().toISOString() }, null, `İstek: ${is}${girdiler.hesap ? ' ' + girdiler.hesap : ''}`);
  }

  async sonCalismalar(adet = 8) {
    const d = await this.istek(`actions/runs?per_page=${adet}`);
    return d.workflow_runs || [];
  }

  async secretler() {
    try {
      const d = await this.istek('actions/secrets?per_page=100');
      return (d.secrets || []).map((s) => s.name);
    } catch {
      return null; // token'ın secret okuma izni yoksa bilinmiyor
    }
  }

  ham(yol) {
    return `https://raw.githubusercontent.com/${this.repo}/main/${yol}`;
  }
}

function b64Coz(b64) {
  const ikili = atob(b64.replace(/\n/g, ''));
  return new TextDecoder().decode(Uint8Array.from(ikili, (c) => c.charCodeAt(0)));
}

function b64Yap(metin) {
  const baytlar = new TextEncoder().encode(metin);
  let ikili = '';
  for (let i = 0; i < baytlar.length; i += 0x8000) ikili += String.fromCharCode(...baytlar.subarray(i, i + 0x8000));
  return btoa(ikili);
}
