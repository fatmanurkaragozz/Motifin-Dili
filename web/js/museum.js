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
    this.scene.background = new THREE.Color('#2b2420');
    this.camera = new THREE.PerspectiveCamera(70, 1, 0.05, 100);
    this.camera.rotation.order = 'YXZ';
    this.raycaster = new THREE.Raycaster();
    this.meshes = [];
    this.placements = [];
    this._layout();
    this._buildRoom();
    this._buildKilims();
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
    const floorTex = woodTexture(); floorTex.repeat.set(this.X / 2, this.Z / 2);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(this.X, this.Z), new THREE.MeshBasicMaterial({ map: floorTex }));
    floor.rotation.x = -Math.PI / 2; floor.name = 'zemin';
    this.floor = floor; this.scene.add(floor);
    const ceil = new THREE.Mesh(new THREE.PlaneGeometry(this.X, this.Z), new THREE.MeshBasicMaterial({ color: '#efe8dd' }));
    ceil.rotation.x = Math.PI / 2; ceil.position.y = 3.6; this.scene.add(ceil);
    const H = 3.6;
    const wall = (w, color, x, z, ry) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, H), new THREE.MeshBasicMaterial({ color }));
      m.position.set(x, H / 2, z); m.rotation.y = ry; this.scene.add(m);
    };
    wall(this.X, '#e7dfd2', 0, -this.Z / 2, 0);
    wall(this.X, '#e2d9cb', 0, this.Z / 2, Math.PI);
    wall(this.Z, '#ddd3c4', this.X / 2, 0, -Math.PI / 2);
    wall(this.Z, '#e4dbce', -this.X / 2, 0, Math.PI / 2);
    // süpürgelik: duvar diplerinde koyu şerit (derinlik algısı)
    const base = new THREE.MeshBasicMaterial({ color: '#5a4636' });
    [[this.X, 0, -this.Z / 2 + 0.01, 0], [this.X, 0, this.Z / 2 - 0.01, Math.PI],
     [this.Z, this.X / 2 - 0.01, 0, -Math.PI / 2], [this.Z, -this.X / 2 + 0.01, 0, Math.PI / 2]].forEach(([w, x, z, r]) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, 0.14), base); m.position.set(x, 0.07, z); m.rotation.y = r; this.scene.add(m);
    });
  }

  _buildKilims() {
    const loader = new THREE.TextureLoader();
    const frameMat = new THREE.MeshBasicMaterial({ color: '#3a2d24' });
    this.kilims.forEach((k, i) => {
      const p = this.placements[i];
      const g = new THREE.Group();
      g.position.set(p.x, CENTER_Y, p.z); g.rotation.y = p.rot;
      const frame = new THREE.Mesh(new THREE.PlaneGeometry(p.w + 0.08, p.h + 0.08), frameMat);
      frame.position.z = -0.005; g.add(frame);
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
