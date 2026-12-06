// "Kilimini yorumlat" akışı: fotoğraf → köşe düzenleme → işlem hattı → sonuç (giriş/kayıt yok).
import { analizBaslat, analizSil, analizTamamla, ayriSunucu, sunucuHazir } from './api.js';
import { CornerEditor } from './corners.js';
import { renderKilim } from './panel.js';

const $ = (id) => document.getElementById(id);
const MAX_SIDE = 2000;

async function downscale(file) {
  // EXIF yönü uygulanır (telefon fotoğrafları); uzun kenar en çok 2000 px.
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
  const s = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * s); c.height = Math.round(bmp.height * s);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close?.();
  return new Promise((res) => c.toBlob(res, 'image/jpeg', 0.9));
}

export class Upload {
  constructor({ onOpen, onClose } = {}) {
    this.dlg = $('yorumlat'); this.id = null; this.onOpen = onOpen; this.onClose = onClose;
    this.editor = new CornerEditor($('kose-tuval'), $('buyutec'));
    $('dosya').addEventListener('change', (e) => e.target.files[0] && this._start(e.target.files[0]));
    $('btn-kose-onay').addEventListener('click', () => this._finish(false));
    $('btn-dondur').addEventListener('click', () => this._finish(true));
    $('btn-bastan').addEventListener('click', () => this._reset());
    $('btn-yeni').addEventListener('click', () => this._reset());
    $('btn-sil').addEventListener('click', async () => { await this._drop(); this._reset('Sonuçlar silindi.'); });
    $('yorumlat-kapat').addEventListener('click', () => this.close());
    this.dlg.addEventListener('keydown', (e) => e.key === 'Escape' && this.close());
    this.hazir = ayriSunucu ? null : true;     // yerel demoda sunucu zaten bu sayfayı sunuyor
    if (ayriSunucu) {
      $('gizlilik-not').textContent = 'Hesap gerekmez. Fotoğrafın, projenin Hugging Face Spaces üzerindeki sunucusunda '
        + 'yalnız bu analiz için işlenir ve en geç 15 dakika içinde silinir. En çok 10 MB.';
    }
  }

  open() {
    this.dlg.hidden = false; this._reset(); this.onOpen?.(); $('yorumlat-kapat').focus();
    this._uyandir();                            // kullanıcı fotoğraf seçerken uyuyan sunucu uyanır
  }

  /** Ayrı sunucu uykudaysa uyanana kadar (en çok 3 dk) yoklar. Dönüş: hazır mı. */
  _uyandir() {
    if (this.hazir === true) return Promise.resolve(true);
    if (this._yoklama) return this._yoklama;
    const not = $('sunucu-durum');
    this._yoklama = (async () => {
      const bitis = Date.now() + 180_000;
      for (let ilk = true; Date.now() < bitis; ilk = false) {
        if (await sunucuHazir(ilk ? 5000 : 10000)) { this.hazir = true; not.hidden = true; return true; }
        not.textContent = 'Sunucu uyanıyor; bir süredir kullanılmadıysa 1-2 dakika sürebilir. Bu sırada fotoğraf seçebilirsin.';
        not.hidden = false;
        await new Promise((r) => setTimeout(r, 5000));
      }
      not.textContent = 'Sunucu şu an yanıt vermiyor; biraz sonra yeniden dene.';
      return false;
    })().finally(() => { this._yoklama = null; });
    return this._yoklama;
  }

  async close() { await this._drop(); this.dlg.hidden = true; this.onClose?.(); }

  async _drop() { if (this.id) { const id = this.id; this.id = null; await analizSil(id); } }

  _step(name) {
    for (const s of ['sec', 'kose', 'bekle', 'sonuc']) $(`adim-${s}`).hidden = s !== name;
  }

  _error(msg) { const e = $('yorumlat-hata'); e.textContent = msg || ''; e.hidden = !msg; }

  async _reset(info) {
    await this._drop();
    $('dosya').value = '';
    this._error(''); this._step('sec');
    if (info) { const e = $('yorumlat-hata'); e.textContent = info; e.hidden = false; e.classList.remove('hata'); setTimeout(() => e.classList.add('hata'), 0); }
  }

  async _start(file) {
    this._error('');
    if (!file.type.startsWith('image/')) return this._error('Lütfen bir görsel dosyası seç.');
    this._step('bekle');
    try {
      if (this.hazir !== true) {
        $('bekle-metin').textContent = 'Sunucu uyanıyor; hazır olunca fotoğrafın yüklenecek…';
        if (!(await this._uyandir())) throw new Error('Sunucu şu an yanıt vermiyor; biraz sonra yeniden dene.');
      }
      $('bekle-metin').textContent = 'Fotoğraf yükleniyor, köşeler aranıyor…';
      await this._drop();
      const r = await analizBaslat(await downscale(file));
      this.id = r.analiz_id;
      this._step('kose');
      await this.editor.load(r.gorsel, r.koseler);
      $('kose-not').textContent = r.otomatik
        ? (r.kilim_sayisi > 1 ? `Fotoğrafta ${r.kilim_sayisi} kilim bulundu; en büyüğü seçildi. ` : '') +
          'Köşeler otomatik önerildi; gerekirse düzelt.'
        : 'Köşeler otomatik bulunamadı; dört köşeyi kilimin köşelerine sürükle.';
    } catch (e) { this._step('sec'); this._error(e.message); }
  }

  async _finish(rotate) {
    if (!this.id) return;
    this._error(''); this._step('bekle');
    $('bekle-metin').textContent = 'Kilim düzleştiriliyor, renkler ve motifler çıkarılıyor…';
    try {
      const r = await analizTamamla(this.id, this.editor.corners(), rotate);
      this._step('sonuc');
      renderKilim($('sonuc-icerik'), {
        baslik: 'Senin kilimin',
        alt: r.mod === 'C' ? 'Köşe kullanılmadı; dokuma yönüne göre döndürüldü.' : 'Köşelere göre düzleştirildi.',
        atif: null, gorsel: r.duzeltilmis, svg: r.yeniden_svg, palet: r.palet, motifler: r.motifler,
        etiket_kaynagi: 'otomatik tespit', anlati: r.anlati,
        uyari: `${r.uyari} Sonuçlar ${r.silinme_dk} dakika içinde sunucudan silinir.`,
      });
    } catch (e) { this._step('kose'); this._error(e.message); }
  }
}
