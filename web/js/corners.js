// Köşe düzenleyici: dört sürüklenebilir tutamaç, kadraj dışı köşeler için kenar boşluğu, dokunmatikte büyüteç.

const PAD = 0.08;                       // görselin çevresindeki boş alan (görsel boyutuna oranla)
const HANDLE = 14;                      // tutamaç yarıçapı (CSS piksel)
const NAMES = ['sol üst', 'sağ üst', 'sağ alt', 'sol alt'];

export class CornerEditor {
  constructor(canvas, loupe) {
    this.c = canvas; this.loupe = loupe; this.g = canvas.getContext('2d');
    this.img = null; this.pts = []; this.active = -1;
    canvas.addEventListener('pointerdown', (e) => this._down(e));
    canvas.addEventListener('pointermove', (e) => this._move(e));
    canvas.addEventListener('pointerup', () => this._up());
    canvas.addEventListener('pointercancel', () => this._up());
    window.addEventListener('resize', () => this.img && this._fit());
  }

  async load(url, corners) {
    this.img = await new Promise((res, rej) => {
      const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error('Görsel yüklenemedi.')); i.src = url;
    });
    this.pts = corners.map(([x, y]) => [x, y]);
    this._fit();
  }

  _fit() {
    const W = this.img.naturalWidth, H = this.img.naturalHeight;
    const cssW = this.c.parentElement.clientWidth || 600;
    const maxH = Math.max(240, window.innerHeight * 0.58);
    const fw = W * (1 + 2 * PAD), fh = H * (1 + 2 * PAD);
    this.scale = Math.min(cssW / fw, maxH / fh);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.cssW = fw * this.scale; this.cssH = fh * this.scale;
    this.c.style.width = `${this.cssW}px`; this.c.style.height = `${this.cssH}px`;
    this.c.width = Math.round(this.cssW * dpr); this.c.height = Math.round(this.cssH * dpr);
    this.g.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.ox = W * PAD * this.scale; this.oy = H * PAD * this.scale;
    this.draw();
  }

  _toScreen([x, y]) { return [this.ox + x * this.scale, this.oy + y * this.scale]; }
  _toImage(sx, sy) { return [(sx - this.ox) / this.scale, (sy - this.oy) / this.scale]; }

  draw() {
    const g = this.g, W = this.img.naturalWidth, H = this.img.naturalHeight;
    g.clearRect(0, 0, this.cssW, this.cssH);
    g.fillStyle = '#9b9086'; g.fillRect(0, 0, this.cssW, this.cssH);
    g.drawImage(this.img, this.ox, this.oy, W * this.scale, H * this.scale);
    const s = this.pts.map((p) => this._toScreen(p));
    g.lineWidth = 2; g.strokeStyle = '#f2b705'; g.fillStyle = 'rgba(242,183,5,.12)';
    g.beginPath(); s.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); g.fill(); g.stroke();
    s.forEach(([x, y], i) => {
      g.beginPath(); g.arc(x, y, HANDLE, 0, Math.PI * 2);
      g.fillStyle = i === this.active ? '#a3361f' : 'rgba(255,255,255,.9)'; g.fill();
      g.lineWidth = 2; g.strokeStyle = '#231d18'; g.stroke();
      g.fillStyle = i === this.active ? '#fff' : '#231d18'; g.font = '600 12px system-ui'; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillText(String(i + 1), x, y);
    });
  }

  _pos(e) { const r = this.c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }

  _down(e) {
    const [x, y] = this._pos(e);
    let best = -1, bd = Infinity;
    this.pts.forEach((p, i) => { const [sx, sy] = this._toScreen(p); const d = Math.hypot(sx - x, sy - y); if (d < bd) { bd = d; best = i; } });
    if (bd > HANDLE * 2.4) return;
    this.active = best; this.touch = e.pointerType === 'touch';
    this.c.setPointerCapture(e.pointerId); this._move(e);
  }

  _move(e) {
    if (this.active < 0) return;
    const [x, y] = this._pos(e);
    const W = this.img.naturalWidth, H = this.img.naturalHeight;
    let [ix, iy] = this._toImage(x, y);
    ix = Math.max(-W * PAD, Math.min(W * (1 + PAD), ix)); iy = Math.max(-H * PAD, Math.min(H * (1 + PAD), iy));
    this.pts[this.active] = [ix, iy];
    this.draw();
    if (this.touch && this.loupe) this._drawLoupe(ix, iy);
  }

  _up() { this.active = -1; if (this.loupe) this.loupe.hidden = true; this.draw(); }

  _drawLoupe(ix, iy) {
    const L = this.loupe, g = L.getContext('2d'), r = 40;           // 80 px'lik bölge 140 px'e büyür
    L.hidden = false;
    g.fillStyle = '#9b9086'; g.fillRect(0, 0, L.width, L.height);
    g.drawImage(this.img, ix - r, iy - r, 2 * r, 2 * r, 0, 0, L.width, L.height);
    g.strokeStyle = '#a3361f'; g.lineWidth = 2;
    g.beginPath(); g.moveTo(L.width / 2, 0); g.lineTo(L.width / 2, L.height); g.moveTo(0, L.height / 2); g.lineTo(L.width, L.height / 2); g.stroke();
  }

  corners() { return this.pts.map(([x, y]) => [Math.round(x * 10) / 10, Math.round(y * 10) / 10]); }
  static names() { return NAMES; }
}
