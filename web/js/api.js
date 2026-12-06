// Sunucu API'si ile konuşan küçük yardımcılar (server/app.py).

async function json(res) {
  if (!res.ok) {
    let msg = `Sunucu hatası (${res.status})`;
    try { msg = (await res.json()).detail || msg; } catch { /* gövde yok */ }
    throw new Error(msg);
  }
  return res.json();
}

export async function kilimleriGetir() {
  // Sunucu yoksa (statik açılış) doğrudan JSON dosyası okunur.
  try { return await json(await fetch('/api/kilimler')); }
  catch { return json(await fetch('data/kilims.json')); }
}

export async function analizBaslat(blob) {
  const form = new FormData();
  form.append('gorsel', blob, 'kilim.jpg');
  return json(await fetch('/api/analiz', { method: 'POST', body: form }));
}

export async function analizTamamla(id, koseler, dondur = false) {
  return json(await fetch(`/api/analiz/${encodeURIComponent(id)}/tamamla`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ koseler: dondur ? null : koseler, dondur }),
  }));
}

export async function analizSil(id) {
  try { await fetch(`/api/analiz/${encodeURIComponent(id)}`, { method: 'DELETE' }); } catch { /* yoksay */ }
}
