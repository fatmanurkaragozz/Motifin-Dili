// Sunucu API'si ile konuşan küçük yardımcılar (server/app.py).
// Yerelde API aynı adrestedir; yayında (GitHub Pages) müze verisi statik dosyadan okunur,
// yalnız "kilimini yorumlat" ayrı sunucuya (Hugging Face Spaces) gider (K-027).
import { API_TABANI } from './ayar.js';

const TABAN = API_TABANI === null ? null : API_TABANI.replace(/\/+$/, '');
export const yorumlatVar = TABAN !== null;       // null: sunucusuz statik yayın
export const ayriSunucu = Boolean(TABAN);
const url = (yol) => TABAN + yol;               // sunucunun döndürdüğü /api/... yolları da buradan geçer

const ULASILAMADI = 'Sunucuya ulaşılamadı. Sunucu bir süredir kullanılmadıysa uyanması 1-2 dakika sürebilir; '
  + 'biraz sonra yeniden dene.';

async function istek(yol, secenek) {
  try { return await fetch(url(yol), secenek); }
  catch { throw new Error(ULASILAMADI); }       // ağ hatası / uyuyan sunucu (CORS başlığı olmayan bekleme sayfası)
}

async function json(res) {
  if (!res.ok) {
    let msg = `Sunucu hatası (${res.status})`;
    try { msg = (await res.json()).detail || msg; } catch { /* gövde yok */ }
    if (res.status === 502 || (res.status === 503 && msg.startsWith('Sunucu hatası'))) msg = ULASILAMADI;
    throw new Error(msg);
  }
  return res.json();
}

export async function kilimleriGetir() {
  if (!yorumlatVar || ayriSunucu) return json(await fetch('data/kilims.json'));
  // Sunucu yoksa (statik açılış) doğrudan JSON dosyası okunur.
  try { return await json(await fetch('/api/kilimler')); }
  catch { return json(await fetch('data/kilims.json')); }
}

/** Sunucu hazır mı? Uyuyan sunucuyu uyandırmak için de kullanılır. */
export async function sunucuHazir(sureMs = 8000) {
  try {
    const r = await fetch(url('/api/saglik'), { signal: AbortSignal.timeout(sureMs), cache: 'no-store' });
    return r.ok && (await r.json()).durum === 'hazir';
  } catch { return false; }
}

export async function analizBaslat(blob) {
  const form = new FormData();
  form.append('gorsel', blob, 'kilim.jpg');
  const r = await json(await istek('/api/analiz', { method: 'POST', body: form }));
  return { ...r, gorsel: url(r.gorsel) };
}

export async function analizTamamla(id, koseler, dondur = false) {
  const r = await json(await istek(`/api/analiz/${encodeURIComponent(id)}/tamamla`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ koseler: dondur ? null : koseler, dondur }),
  }));
  for (const k of ['duzeltilmis', 'yeniden_png', 'yeniden_svg', 'motifler_png']) if (r[k]) r[k] = url(r[k]);
  return r;
}

export async function analizSil(id) {
  try { await fetch(url(`/api/analiz/${encodeURIComponent(id)}`), { method: 'DELETE' }); } catch { /* yoksay */ }
}
