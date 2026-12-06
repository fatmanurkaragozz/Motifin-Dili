// Sanal müze: salonu kurar, gezinmeyi, yaklaşınca açılan paneli, liste görünümünü ve yükleme akışını bağlar.
import { kilimleriGetir, yorumlatVar } from './api.js';
import { Controls } from './controls.js';
import { Museum } from './museum.js';
import { museumData, renderKilim } from './panel.js';
import { Upload } from './upload.js';

const $ = (id) => document.getElementById(id);
const mobile = matchMedia('(pointer: coarse)').matches || innerWidth < 760;
const panel = $('panel'), panelBody = $('panel-icerik');

let kilims = [], museum = null, controls = null;
let shown = -1, dismissed = -1, candidate = -1, candidateSince = 0, current = 0;

function openPanel(i, secili = null) {
  shown = i; current = i;
  renderKilim(panelBody, museumData(kilims[i], mobile), { secili });
  panel.hidden = false;
}
function closePanel() { if (shown >= 0) dismissed = shown; shown = -1; panel.hidden = true; }
$('panel-kapat').addEventListener('click', closePanel);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !panel.hidden && $('yorumlat').hidden) closePanel(); });

function goToKilim(i) {
  current = (i + kilims.length) % kilims.length;
  dismissed = -1;
  controls?.goTo(museum.viewPose(current));
}
$('btn-onceki').addEventListener('click', () => goToKilim(current - 1));
$('btn-sonraki').addEventListener('click', () => goToKilim(current + 1));

// Liste görünümü (zayıf cihazlar ve erişilebilirlik için 3D'ye seçenek)
function buildList() {
  const grid = $('liste-izgara');
  grid.replaceChildren(...kilims.map((k, i) => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'kart';
    const img = document.createElement('img');
    img.src = k.gorsel_mobil; img.alt = ''; img.loading = 'lazy';
    const s = document.createElement('span');
    const t = document.createElement('b');
    const d = museumData(k, true);
    t.textContent = d.baslik;
    s.append(t, k.anlati.ozet);
    b.append(img, s);
    b.addEventListener('click', () => {
      if (museum) { toggleList(false); goToKilim(i); }
      openPanel(i);
    });
    return b;
  }));
}
function toggleList(on) {
  $('liste').hidden = !on;
  $('btn-liste').setAttribute('aria-pressed', String(on));
  $('btn-liste').textContent = on ? (museum ? 'Salon' : 'Liste') : 'Liste';
}
$('btn-liste').addEventListener('click', () => toggleList($('liste').hidden));

// "Kilimini yorumlat" sunucu ister: sunucusuz yayında (GitHub Pages) düğme ve tanıtım cümlesi hiç gösterilmez.
if (yorumlatVar) {
  const upload = new Upload({ onOpen: closePanel });
  $('btn-yorumlat').addEventListener('click', () => upload.open());
} else {
  $('btn-yorumlat').hidden = true;
  $('giris-yorumlat').hidden = true;
}

// Giriş kartı: ilk açılışta gösterilir (bu tarayıcıda bir kez "Müzeye gir" denince bir daha kendiliğinden açılmaz);
// "Hakkında" ile her zaman açılabilir. Tarayıcı depolaması yoksa her açılışta gösterilir.
const GIRIS_KEY = 'motifin-dili-giris-goruldu';
function showIntro() { closePanel(); $('giris').hidden = false; $('btn-gir').focus(); }
function hideIntro() {
  $('giris').hidden = true;
  try { localStorage.setItem(GIRIS_KEY, '1'); } catch { /* depolama kapalı: sorun değil */ }
}
$('btn-gir').addEventListener('click', hideIntro);
$('btn-hakkinda').addEventListener('click', showIntro);
$('giris').addEventListener('keydown', (e) => e.key === 'Escape' && hideIntro());
function introSeen() { try { return localStorage.getItem(GIRIS_KEY) === '1'; } catch { return false; } }
if (!introSeen() && !location.hash.includes('k=') && !location.hash.includes('salon')) showIntro();   // #salon: kartı atla

function loop(prev) {
  requestAnimationFrame((now) => {
    const dt = Math.min(0.05, (now - prev) / 1000);
    controls.update(dt);
    // Yaklaşınca panel: aynı kilim 300 ms boyunca öndeyse ve hareket bittiyse açılır
    const near = museum.nearest();
    if (near !== candidate) { candidate = near; candidateSince = now; }
    if (near < 0 && dismissed >= 0 && museum.nearest(4.5, 60) !== dismissed) dismissed = -1;   // uzaklaşınca tekrar açılabilir
    if (near >= 0 && near !== shown && near !== dismissed && !controls.moving && now - candidateSince > 300) openPanel(near);
    if (shown >= 0 && near < 0 && museum.nearest(3.6, 55) !== shown) closePanel(), dismissed = -1;
    museum.render();
    loop(now);
  });
}

async function start() {
  try {
    kilims = (await kilimleriGetir()).kilimler;
  } catch (e) {
    $('yukleniyor').textContent = `Müze verisi yüklenemedi: ${e.message}`;
    return;
  }
  buildList();
  try {
    museum = new Museum($('tuval'), kilims, { mobile });
  } catch {
    $('yukleniyor').textContent = 'Bu cihazda 3D salon açılamadı; liste görünümü gösteriliyor.';
    $('btn-liste').hidden = true;
    toggleList(true);
    return;
  }
  controls = new Controls(museum, $('tuval'), {
    onTap: (hit) => (hit.kilim !== undefined ? goToKilim(hit.kilim) : controls.walkToPoint(hit.zemin)),
  });
  const b = museum.bounds();
  controls.x = 0; controls.z = b.z - 0.6; controls.yaw = 0;     // güney duvarı önünden kuzeye bakış
  window.addEventListener('resize', () => museum.resize());
  if (!mobile) $('ipucu').textContent = 'Sürükle: etrafa bak · Tıkla: kilime git · WASD / oklar: yürü';
  $('yukleniyor').hidden = true;
  openFromHash();
  window.addEventListener('hashchange', openFromHash);
  loop(performance.now());
}

// Doğrudan bağlantı: #k=<kilim_id> o kilimin önüne götürür ve panelini açar (sunum için)
function openFromHash() {
  const q = new URLSearchParams(location.hash.slice(1));
  const id = q.get('k');
  const i = kilims.findIndex((k) => k.id === id);
  if (i < 0) return;
  goToKilim(i);
  const p = museum.viewPose(i);
  controls.x = p.x; controls.z = p.z; controls.yaw = p.yaw; controls.pitch = 0; controls.tween = null;
  openPanel(i, q.get('m'));                         // &m=<motif>: o motif seçili açılır
}

start();
