// Kilim paneli: müze kilimi ya da yükleme sonucu için ortak görünüm.
// Tüm metinler textContent ile eklenir (Commons başlıkları, yazar adları güvenilmeyen metindir).

const SVG_NS = 'http://www.w3.org/2000/svg';

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const c of children) if (c) e.append(c);
  return e;
}

function safeUrl(u) {
  try { const x = new URL(u, location.href); return ['http:', 'https:'].includes(x.protocol) ? x.href : null; }
  catch { return null; }
}

function attribution(atif) {
  if (!atif) return null;
  const p = el('p', { class: 'atif' });
  p.append('Fotoğraf: ', atif.yazar || 'bilinmiyor', ' · ');
  const lic = safeUrl(atif.lisans_url);
  p.append(lic ? el('a', { href: lic, target: '_blank', rel: 'noopener', text: atif.lisans }) : atif.lisans || '');
  const src = safeUrl(atif.kaynak_url);
  if (src) { p.append(' · '); p.append(el('a', { href: src, target: '_blank', rel: 'noopener', text: 'Wikimedia Commons' })); }
  return p;
}

function motifCounts(motifler) {
  const m = new Map();
  for (const x of motifler) m.set(x.sinif, { ad: x.ad, n: (m.get(x.sinif)?.n || 0) + 1 });
  return [...m.entries()].sort((a, b) => b[1].n - a[1].n);
}

function viewer(data, initial = null) {
  const wrap = el('div');
  const tabs = el('div', { class: 'sekmeler', role: 'tablist' });
  const area = el('div', { class: 'gorsel' });
  const chips = el('div', { class: 'cipler', 'aria-label': 'Motifler' });
  let selected = data.motifler.some((m) => m.sinif === initial) ? initial : null;

  const views = [
    ['Fotoğraf', () => img(data.gorsel, 'Düzeltilmiş kilim fotoğrafı')],
    ['Motifler', () => withBoxes()],
    ['Dijital çizim', () => img(data.svg, 'Dijital yeniden çizim')],
    ['Palet', () => palette()],
  ];
  function img(src, alt) { const i = el('img', { src, alt, loading: 'lazy', decoding: 'async' }); return i; }
  function withBoxes() {
    const box = el('div', { style: 'position:relative' });
    box.append(img(data.gorsel, 'Kilim ve tanınan motiflerin kutuları'));
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('class', 'kutular' + (selected ? ' secim-var' : '')); svg.setAttribute('viewBox', '0 0 1 1');
    svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('aria-hidden', 'true');
    const chosen = selected ? data.motifler.filter((m) => m.sinif === selected) : [];
    if (chosen.length) {
      // Spot etkisi: kilimin geri kalanı karartılır, seçili motiflerin kutuları delik olarak aydınlık kalır.
      const d = ['M0 0H1V1H0Z', ...chosen.map(({ kutu: [x, y, w, h] }) => `M${x} ${y}h${w}v${h}h${-w}Z`)].join(' ');
      const shade = document.createElementNS(SVG_NS, 'path');
      shade.setAttribute('d', d); shade.setAttribute('fill-rule', 'evenodd'); shade.setAttribute('class', 'karartma');
      svg.append(shade);
    }
    for (const m of data.motifler) {
      const [x, y, w, h] = m.kutu;
      const on = selected && m.sinif === selected;
      const cls = selected ? (on ? 'secili' : 'soluk') : 'normal';
      for (const layer of ['dis', 'ic']) {             // dışta açık, içte koyu çizgi: her zeminde görünür
        const r = document.createElementNS(SVG_NS, 'rect');
        r.setAttribute('x', x); r.setAttribute('y', y); r.setAttribute('width', w); r.setAttribute('height', h);
        r.setAttribute('class', `kutu-${layer} ${cls}`);
        r.dataset.sinif = m.sinif;
        if (layer === 'ic') {
          const t = document.createElementNS(SVG_NS, 'title'); t.textContent = m.ad + (m.guven ? ` (güven ${m.guven})` : '');
          r.append(t);
        }
        svg.append(r);
      }
    }
    box.append(svg);
    return box;
  }
  function palette() {
    const box = el('div');
    const bar = el('div', { class: 'palet', role: 'img', 'aria-label': 'Renk paleti' });
    for (const p of data.palet) bar.append(el('div', { style: `flex:${p.oran};background:${/^#[0-9a-f]{6}$/i.test(p.hex) ? p.hex : '#999'}` }));
    const list = el('div', { class: 'paletler' });
    for (const p of data.palet) list.append(el('span', { text: `${p.hex} %${Math.round(p.oran * 100)}` }));
    box.append(bar, list);
    return box;
  }
  let current = 0;
  function show(i) {
    current = i;
    [...tabs.children].forEach((t, j) => t.setAttribute('aria-selected', String(i === j)));
    area.replaceChildren(views[i][1]());
  }
  views.forEach(([name], i) => tabs.append(el('button', { class: 'sekme', role: 'tab', type: 'button', text: name, onclick: () => show(i) })));
  for (const [sinif, { ad, n }] of motifCounts(data.motifler)) {
    chips.append(el('button', {
      class: 'cip', type: 'button', 'aria-pressed': String(sinif === selected), text: `${ad} · ${n}`,
      onclick: (ev) => {
        selected = selected === sinif ? null : sinif;
        [...chips.children].forEach((c) => c.setAttribute('aria-pressed', String(c === ev.currentTarget && selected !== null)));
        show(1);
      },
    }));
  }
  wrap.append(tabs, area, chips);
  show(data.motifler.length ? 1 : 0);
  return wrap;
}

function narrative(anlati) {
  const box = el('section', { class: 'anlati' });
  box.append(el('h3', { text: 'Bu kilimde anlatılanlar' }));
  if (!anlati) { box.append(el('p', { text: 'Anlatı üretilemedi.' })); return box; }
  box.append(el('p', { text: anlati.ozet }));
  if (anlati.tema_agirliklari?.length) {
    const c = el('div', { class: 'cipler', 'aria-label': 'Öne çıkan temalar' });
    for (const t of anlati.tema_agirliklari) c.append(el('span', { class: 'cip tema-cip', text: t.tema }));
    box.append(c);
  }
  for (const t of anlati.temalar || []) {
    box.append(el('h4', { text: t.tema }));
    const ul = el('ul');
    for (const c of t.cumleler) {
      const li = el('li');
      li.append(el('b', { text: `${c.motif_adi}: ` }), c.metin + ' ');
      const k = el('span', { class: 'kaynak', title: c.kaynak, text: `[${c.kaynak_kisa}${c.dogrulama === 'dogrudan' ? '' : ' · ikincil atıf'}]` });
      li.append(k);
      ul.append(li);
    }
    box.append(ul);
  }
  if (anlati.yorumsuz?.length) box.append(el('p', { class: 'kucuk', text: `Yorumu olmayan sınıflar: ${anlati.yorumsuz.join(', ')}` }));
  box.append(el('p', { class: 'uyari', text: anlati.uyari }));
  return box;
}

/** data: {baslik, alt, atif, gorsel, svg, palet, motifler, etiket_kaynagi, anlati, uyari} */
export function renderKilim(container, data, { secili = null } = {}) {
  const h = el('h2', { text: data.baslik });
  if (data.etiket_kaynagi) h.append(el('span', { class: 'rozet', text: data.etiket_kaynagi }));
  // replaceChildren null'ı "null" yazısına çevirir; boş parçalar önce süzülür.
  container.replaceChildren(...[
    h,
    data.alt ? el('p', { class: 'alt', text: data.alt }) : null,
    viewer(data, secili),
    attribution(data.atif),
    narrative(data.anlati),
    data.uyari ? el('p', { class: 'uyari', text: data.uyari }) : null,
  ].filter(Boolean));
  container.scrollTop = 0;
}

/** Müze kaydını panel verisine çevirir. */
export function museumData(k, mobile) {
  const region = k.bolge && k.bolge !== 'belirsiz' ? k.bolge : null;
  return {
    baslik: region ? `${region} kilimi` : 'Anadolu kilimi', alt: k.baslik, atif: k.atif,
    gorsel: mobile ? k.gorsel_mobil : k.gorsel, svg: k.svg, palet: k.palet, motifler: k.motifler,
    etiket_kaynagi: k.etiket_kaynagi, anlati: k.anlati,
  };
}
