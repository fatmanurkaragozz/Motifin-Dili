// Üç boyutlu tek salon: kilimler duvarlara gerçek en-boy oranlarıyla asılır (K-025).
// Mobil GPU için ışıksız malzemeler (MeshBasicMaterial) ve tuvalde üretilen zemin dokusu kullanılır.
import * as THREE from '../vendor/three.module.min.js';

const MAX_W = 2.4, MAX_H = 1.9, GAP = 1.1, MARGIN = 0.9, CENTER_Y = 1.6, EYE = 1.6;

function woodTexture() {
  const c = document.createElement('canvas'); c.width = c.height = 512;
  const g = c.getContext('2d');
  for (let i = 0; i < 8; i++) {                       // 8 tahta şerit, hafif ton farkı
    const t = 0.92 + ((i * 37) % 9) / 100;
    g.fillStyle = `rgb(${Math.round(150 * t)},${Math.round(108 * t)},${Math.round(72 * t)})`;
    g.fillRect(0, i * 64, 512, 64);
    g.fillStyle = 'rgba(60,35,20,.35)'; g.fillRect(0, i * 64, 512, 2);
    g.fillRect(((i * 173) % 512), i * 64, 2, 64);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

// Işık etkileri gerçek ışık hesabı olmadan, eklemeli karışımlı (additive) yarı saydam dokularla taklit edilir:
// mobil GPU'da ucuzdur ve tüm cihazlarda aynı görünür.
function glowTexture() {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(0.35, 'rgba(255,255,255,.55)');
  r.addColorStop(0.7, 'rgba(255,255,255,.12)'); r.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = r; g.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function beamTexture() {                             // huzme: kaynağa yakın parlak, uca doğru sönük
  const c = document.createElement('canvas'); c.width = 4; c.height = 128;
  const g = c.getContext('2d');
  const l = g.createLinearGradient(0, 0, 0, 128);
  l.addColorStop(0, 'rgba(255,255,255,.9)'); l.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = l; g.fillRect(0, 0, 4, 128);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

const additive = (map, color, opacity) => new THREE.MeshBasicMaterial({
  map, color, opacity, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
});

// Giriş tabelası: koyu ahşap plaka, altın çerçeve, kilim baklavası şeritleri, başlık ve alt başlık
function signTexture(title, subtitle) {
  const c = document.createElement('canvas'); c.width = 2048; c.height = 520;
  const g = c.getContext('2d');
  g.fillStyle = '#24180f'; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = '#c9a45c'; g.lineWidth = 6; g.strokeRect(22, 22, c.width - 44, c.height - 44);
  const band = (y) => {                                  // kilim baklavası şeridi
    const colors = ['#a3361f', '#c9a45c', '#e8dcc6', '#3d5a6c'];
    for (let i = 0, x = 60; x < c.width - 60; x += 56, i++) {
      g.fillStyle = colors[i % colors.length];
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + 22, y - 16); g.lineTo(x + 44, y); g.lineTo(x + 22, y + 16); g.closePath(); g.fill();
    }
  };
  band(66); band(c.height - 66);
  g.textAlign = 'center'; g.textBaseline = 'middle';
  if ('letterSpacing' in g) g.letterSpacing = '18px';
  g.fillStyle = '#ecd9ad'; g.font = '600 168px Georgia, "Times New Roman", serif';
  g.fillText(title, c.width / 2, 222);
  if ('letterSpacing' in g) g.letterSpacing = '10px';
  g.fillStyle = '#c9a45c'; g.font = '500 58px Georgia, "Times New Roman", serif';
  g.fillText(subtitle, c.width / 2, 362);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function labelTexture(title, line2) {
  const c = document.createElement('canvas'); c.width = 768; c.height = 192;
  const g = c.getContext('2d');
  g.fillStyle = '#f7f2ea'; g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = '#231d18'; g.font = '600 44px system-ui, sans-serif';
  g.fillText(title.slice(0, 30), 28, 78);
  g.fillStyle = '#5e544b'; g.font = '30px system-ui, sans-serif';
  g.fillText(line2.slice(0, 46), 28, 136);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class Museum {
  constructor(canvas, kilims, { mobile = false } = {}) {
    this.kilims = kilims;
    this.mobile = mobile;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: !mobile, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, mobile ? 1.5 : 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color('#1b1612');
    this.camera = new THREE.PerspectiveCamera(70, 1, 0.05, 100);
    this.camera.rotation.order = 'YXZ';
    this.raycaster = new THREE.Raycaster();
    this.meshes = [];
    this.placements = [];
    this._layout();
    this._buildRoom();
    this._buildKilims();
    this._buildSign();
    this.resize();
  }

  _layout() {
    const sizes = this.kilims.map((k) => {
      const a = k.boyut[0] / k.boyut[1];
      const h = Math.min(MAX_H, MAX_W / a);
      return { w: h * a, h };
    });
    const total = sizes.reduce((s, z) => s + z.w + GAP, 0);
    const target = total / 4;
    const walls = [[], [], [], []];                 // kuzey, doğu, güney, batı (saat yönü)
    let wall = 0, used = 0;
    sizes.forEach((s, i) => {
      if (used > 0 && used + s.w > target * 1.15 && wall < 3) { wall += 1; used = 0; }
      walls[wall].push(i); used += s.w + GAP;
    });
    const len = (ids) => ids.reduce((s, i) => s + sizes[i].w + GAP, 0) - (ids.length ? GAP : 0);
    this.X = Math.max(6, Math.max(len(walls[0]), len(walls[2])) + 2 * MARGIN);
    this.Z = Math.max(6, Math.max(len(walls[1]), len(walls[3])) + 2 * MARGIN);
    const X2 = this.X / 2, Z2 = this.Z / 2;
    // Her duvar: başlangıç noktası, ilerleme yönü, kilimin baktığı yön (normal)
    const defs = [
      { o: [-1, -Z2], d: [1, 0], n: [0, 1], rot: 0 },            // kuzey: soldan sağa
      { o: [X2, -1], d: [0, 1], n: [-1, 0], rot: -Math.PI / 2 },  // doğu
      { o: [1, Z2], d: [-1, 0], n: [0, -1], rot: Math.PI },       // güney: sağdan sola
      { o: [-X2, 1], d: [0, -1], n: [1, 0], rot: Math.PI / 2 },   // batı
    ];
    walls.forEach((ids, wi) => {
      const L = len(ids);
      let t = -L / 2;
      const d = defs[wi];
      for (const i of ids) {
        const c = t + sizes[i].w / 2;
        const x = d.d[0] !== 0 ? c * d.d[0] : d.o[0];
        const z = d.d[1] !== 0 ? c * d.d[1] : d.o[1];
        this.placements[i] = { x: x + d.n[0] * 0.03, z: z + d.n[1] * 0.03, rot: d.rot, n: d.n, ...sizes[i] };
        t += sizes[i].w + GAP;
      }
    });
  }

  _buildRoom() {
    this.scene.fog = new THREE.Fog('#1b1612', 9, 30);              // uzaklık hafifçe kararır (derinlik)
    const floorTex = woodTexture(); floorTex.repeat.set(this.X / 2, this.Z / 2);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(this.X, this.Z),
      new THREE.MeshBasicMaterial({ map: floorTex, color: '#8f7d6c' }));   // loş zemin
    floor.rotation.x = -Math.PI / 2; floor.name = 'zemin';
    this.floor = floor; this.scene.add(floor);
    const H = this.H = 4.4;                                          // yüksek galeri tavanı (tabela için yer)
    const ceil = new THREE.Mesh(new THREE.PlaneGeometry(this.X, this.Z), new THREE.MeshBasicMaterial({ color: '#1d1814' }));
    ceil.rotation.x = Math.PI / 2; ceil.position.y = H; this.scene.add(ceil);
    const wall = (w, color, x, z, ry) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, H), new THREE.MeshBasicMaterial({ color }));
      m.position.set(x, H / 2, z); m.rotation.y = ry; this.scene.add(m);
    };
    wall(this.X, '#5d5148', 0, -this.Z / 2, 0);                     // sıcak, koyu galeri duvarları
    wall(this.X, '#584d44', 0, this.Z / 2, Math.PI);
    wall(this.Z, '#544940', this.X / 2, 0, -Math.PI / 2);
    wall(this.Z, '#5a4f46', -this.X / 2, 0, Math.PI / 2);
    // tavanda spot rayları: her duvara paralel, duvardan 0,9 m içeride
    const rail = new THREE.MeshBasicMaterial({ color: '#0f0c0a' });
    const r = 0.9;
    [[this.X - 2 * r, 0, -this.Z / 2 + r, 0], [this.X - 2 * r, 0, this.Z / 2 - r, 0],
     [this.Z - 2 * r, this.X / 2 - r, 0, Math.PI / 2], [this.Z - 2 * r, -this.X / 2 + r, 0, Math.PI / 2]].forEach(([len, x, z, ry]) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(len, 0.04, 0.05), rail);
      m.position.set(x, H - 0.03, z); m.rotation.y = ry; this.scene.add(m);
    });
    // tavanda dağınık loş ışık halkaları (boş tavan karanlık kalmasın)
    const glow = glowTexture();
    for (let gx = -this.X / 2 + 2; gx < this.X / 2 - 1; gx += 3.2) {
      for (let gz = -this.Z / 2 + 2; gz < this.Z / 2 - 1; gz += 3.2) {
        const halo = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 1.4), additive(glow, '#5a4632', 0.5));
        halo.rotation.x = Math.PI / 2; halo.position.set(gx, H - 0.01, gz); this.scene.add(halo);
      }
    }
    // süpürgelik: duvar diplerinde koyu şerit (derinlik algısı)
    const base = new THREE.MeshBasicMaterial({ color: '#5a4636' });
    [[this.X, 0, -this.Z / 2 + 0.01, 0], [this.X, 0, this.Z / 2 - 0.01, Math.PI],
     [this.Z, this.X / 2 - 0.01, 0, -Math.PI / 2], [this.Z, -this.X / 2 + 0.01, 0, Math.PI / 2]].forEach(([w, x, z, r]) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, 0.14), base); m.position.set(x, 0.07, z); m.rotation.y = r; this.scene.add(m);
    });
  }

  _buildKilims() {
    const loader = new THREE.TextureLoader();
    const frameMat = new THREE.MeshBasicMaterial({ color: '#2a2019' });
    const glow = glowTexture(), beam = beamTexture();
    const fixtureMat = new THREE.MeshBasicMaterial({ color: '#2b2520' });
    const bulbMat = new THREE.MeshBasicMaterial({ color: '#fff1d2' });
    this.kilims.forEach((k, i) => {
      const p = this.placements[i];
      const g = new THREE.Group();
      g.position.set(p.x, CENTER_Y, p.z); g.rotation.y = p.rot;
      // duvarda spot halesi (kilimin arkasında, biraz yukarıda)
      const wash = new THREE.Mesh(new THREE.PlaneGeometry(p.w * 1.9 + 0.8, p.h * 1.7 + 1.0), additive(glow, '#c99a62', 0.42));
      wash.position.set(0, 0.18, -0.012); g.add(wash);
      const frame = new THREE.Mesh(new THREE.PlaneGeometry(p.w + 0.08, p.h + 0.08), frameMat);
      frame.position.z = -0.005; g.add(frame);
      // tavandaki spot armatürü ve kilime inen huzme (dünya koordinatlarında)
      const fx = p.x + p.n[0] * 0.9, fz = p.z + p.n[1] * 0.9, fy = this.H - 0.12;
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.16, 12), fixtureMat);
      body.position.set(fx, fy, fz); this.scene.add(body);
      const bulb = new THREE.Mesh(new THREE.CircleGeometry(0.045, 16), bulbMat);
      bulb.position.set(fx, fy - 0.081, fz); bulb.rotation.x = Math.PI / 2; this.scene.add(bulb);
      const from = new THREE.Vector3(fx, fy - 0.08, fz), to = new THREE.Vector3(p.x, CENTER_Y + 0.1, p.z);
      const len = from.distanceTo(to);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(Math.max(p.w, p.h) * 0.55, len, 24, 1, true),
        additive(beam, '#ffd9a3', 0.10));
      cone.position.copy(from).add(to).multiplyScalar(0.5);
      cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), to.clone().sub(from).normalize());
      this.scene.add(cone);
      // zeminde ışık havuzu
      const pool = new THREE.Mesh(new THREE.PlaneGeometry(p.w + 1.2, 1.6), additive(glow, '#8a6a45', 0.45));
      pool.rotation.x = -Math.PI / 2; pool.rotation.z = -p.rot;
      pool.position.set(p.x + p.n[0] * 0.9, 0.006, p.z + p.n[1] * 0.9); this.scene.add(pool);
      const mat = new THREE.MeshBasicMaterial({ color: '#cbbfae' });
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(p.w, p.h), mat);
      mesh.userData.index = i; g.add(mesh); this.meshes.push(mesh);
      loader.load(this.mobile ? k.gorsel_mobil : k.gorsel, (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
        mat.map = tex; mat.color.set('#ffffff'); mat.needsUpdate = true;
      });
      const region = k.bolge && k.bolge !== 'belirsiz' ? `${k.bolge} kilimi` : 'Anadolu kilimi';
      const plate = new THREE.Mesh(new THREE.PlaneGeometry(0.72, 0.18),
        new THREE.MeshBasicMaterial({ map: labelTexture(region, `Foto: ${k.atif.yazar} · ${k.atif.lisans}`) }));
      plate.position.set(Math.min(p.w / 2 - 0.36, 0.6), -p.h / 2 - 0.22, 0); g.add(plate);
      this.scene.add(g);
    });
  }

  /** Ön (kuzey) duvarda, kilimlerin üstünde giriş tabelası; girişte ilk görülen yer. */
  _buildSign() {
    // Kilimlerin üstü ile tavan arasındaki boşluğa sığdır (en yüksek ön duvar kiliminin 10 cm üstünden başlar)
    const topOfKilims = Math.max(...this.placements.filter((p) => p.n[1] === 1).map((p) => CENTER_Y + p.h / 2), 2.4);
    const avail = this.H - 0.15 - (topOfKilims + 0.1);
    const h = Math.max(0.5, Math.min(avail, Math.min(6.0, this.X - 1.2) * 520 / 2048));
    const w = h * 2048 / 520;
    const y = topOfKilims + 0.1 + h / 2;
    const z = -this.Z / 2 + 0.025;
    const halo = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.5, h * 2.6), additive(glowTexture(), '#d6a868', 0.5));
    halo.position.set(0, y, z - 0.005); this.scene.add(halo);
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({
      map: signTexture('MOTİFİN DİLİ', 'ANADOLU KİLİMLERİ SANAL MÜZESİ') }));
    sign.position.set(0, y, z); this.scene.add(sign);
  }

  /** Bir kilimin önünde durulacak yer ve bakış açısı. */
  viewPose(i) {
    const p = this.placements[i];
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const fitH = (p.h * 1.15) / (2 * Math.tan(fov / 2));
    const fitW = (p.w * 1.15) / (2 * Math.tan(fov / 2) * this.camera.aspect);
    const d = Math.min(Math.max(1.6, fitH, fitW), Math.min(this.X, this.Z) - 1.0);
    // Kamera ileri yönü (-sin yaw, -cos yaw) kilime, yani -n yönüne bakmalı → yaw = atan2(n.x, n.z)
    return { x: p.x + p.n[0] * d, z: p.z + p.n[1] * d, yaw: Math.atan2(p.n[0], p.n[1]) };
  }

  bounds() { return { x: this.X / 2 - 0.45, z: this.Z / 2 - 0.45 }; }

  /** Ekran noktasındaki kilim (indeks) ya da zemin noktası. */
  pick(nx, ny) {
    this.raycaster.setFromCamera(new THREE.Vector2(nx, ny), this.camera);
    const hit = this.raycaster.intersectObjects([...this.meshes, this.floor], false)[0];
    if (!hit) return null;
    if (hit.object === this.floor) return { zemin: hit.point };
    return { kilim: hit.object.userData.index };
  }

  /** Kameranın önünde ve yakınında olan kilim (yoksa -1). */
  nearest(maxDist = 2.8, maxAngleDeg = 35) {
    const cam = this.camera.position;
    const fwd = new THREE.Vector3(); this.camera.getWorldDirection(fwd); fwd.y = 0; fwd.normalize();
    let best = -1, bestD = Infinity;
    this.placements.forEach((p, i) => {
      const v = new THREE.Vector3(p.x - cam.x, 0, p.z - cam.z);
      const dist = v.length();
      if (dist > maxDist + Math.max(p.w, p.h) * 0.4) return;
      const ang = THREE.MathUtils.radToDeg(fwd.angleTo(v.normalize()));
      if (ang <= maxAngleDeg && dist < bestD) { best = i; bestD = dist; }
    });
    return best;
  }

  resize() {
    const c = this.renderer.domElement;
    const w = c.clientWidth || window.innerWidth, h = c.clientHeight || window.innerHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.fov = w < h ? 78 : 68;            // dikey telefonda biraz daha geniş açı
    this.camera.updateProjectionMatrix();
  }

  render() { this.renderer.render(this.scene, this.camera); }
}

export { EYE };
