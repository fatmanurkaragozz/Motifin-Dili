// Birinci şahıs gezinme: sürükleyerek bakma, dokununca kilime/zemine yürüme, WASD/ok tuşları.
import { EYE } from './museum.js';

const SPEED = 2.2;            // m/sn
const TAP_PX = 8, TAP_MS = 350;

export class Controls {
  constructor(museum, dom, { onTap } = {}) {
    this.m = museum; this.dom = dom; this.onTap = onTap;
    this.x = 0; this.z = 0; this.yaw = 0; this.pitch = 0;
    this.keys = new Set(); this.tween = null; this.drag = null;
    dom.addEventListener('pointerdown', (e) => this._down(e));
    window.addEventListener('pointermove', (e) => this._move(e));
    window.addEventListener('pointerup', (e) => this._up(e));
    window.addEventListener('keydown', (e) => {
      if (e.target.closest('input, textarea, [role="dialog"]')) return;
      this.keys.add(e.key.toLowerCase());
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()));
    window.addEventListener('blur', () => this.keys.clear());
  }

  _down(e) {
    this.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, t: performance.now() };
    this.dom.setPointerCapture?.(e.pointerId);
  }

  _move(e) {
    if (!this.drag || e.pointerId !== this.drag.id) return;
    const dx = e.clientX - this.drag.x, dy = e.clientY - this.drag.y;
    this.drag.x = e.clientX; this.drag.y = e.clientY;
    const k = e.pointerType === 'touch' ? 0.006 : 0.004;
    this.yaw += dx * k; this.pitch = Math.max(-0.7, Math.min(0.7, this.pitch + dy * k));
    if (Math.hypot(e.clientX - this.drag.sx, e.clientY - this.drag.sy) > TAP_PX) this.tween = null;
  }

  _up(e) {
    if (!this.drag || e.pointerId !== this.drag.id) return;
    const moved = Math.hypot(e.clientX - this.drag.sx, e.clientY - this.drag.sy);
    const quick = performance.now() - this.drag.t < TAP_MS;
    this.drag = null;
    if (moved > TAP_PX || !quick) return;
    const r = this.dom.getBoundingClientRect();
    const hit = this.m.pick(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    if (hit && this.onTap) this.onTap(hit);
  }

  /** Belirli bir konuma ve bakışa yumuşak geçiş. */
  goTo({ x, z, yaw }, ms = 900) {
    let dyaw = (yaw ?? this.yaw) - this.yaw;
    dyaw = Math.atan2(Math.sin(dyaw), Math.cos(dyaw));            // en kısa dönüş
    this.tween = { t0: performance.now(), ms, from: { x: this.x, z: this.z, yaw: this.yaw, pitch: this.pitch },
                   to: { x, z, yaw: this.yaw + dyaw, pitch: 0 } };
  }

  walkToPoint(p) {
    const b = this.m.bounds();
    const x = Math.max(-b.x, Math.min(b.x, p.x)), z = Math.max(-b.z, Math.min(b.z, p.z));
    this.goTo({ x, z, yaw: Math.atan2(-(x - this.x), -(z - this.z)) }, 1100);
  }

  update(dt) {
    if (this.tween) {
      const { t0, ms, from, to } = this.tween;
      let u = Math.min(1, (performance.now() - t0) / ms);
      u = u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;        // yumuşak başla-dur
      this.x = from.x + (to.x - from.x) * u; this.z = from.z + (to.z - from.z) * u;
      this.yaw = from.yaw + (to.yaw - from.yaw) * u; this.pitch = from.pitch + (to.pitch - from.pitch) * u;
      if (u >= 1) this.tween = null;
    }
    const k = this.keys;
    const f = (k.has('w') || k.has('arrowup') ? 1 : 0) - (k.has('s') || k.has('arrowdown') ? 1 : 0);
    const s = (k.has('d') ? 1 : 0) - (k.has('a') ? 1 : 0);
    const turn = (k.has('arrowleft') ? 1 : 0) - (k.has('arrowright') ? 1 : 0);
    if (f || s || turn) {
      this.tween = null;
      this.yaw += turn * 1.6 * dt;
      const sin = Math.sin(this.yaw), cos = Math.cos(this.yaw);
      this.x += (-sin * f + cos * s) * SPEED * dt;
      this.z += (-cos * f - sin * s) * SPEED * dt;
    }
    const b = this.m.bounds();
    this.x = Math.max(-b.x, Math.min(b.x, this.x)); this.z = Math.max(-b.z, Math.min(b.z, this.z));
    const cam = this.m.camera;
    cam.position.set(this.x, EYE, this.z);
    cam.rotation.set(this.pitch, this.yaw, 0);
  }

  get moving() { return !!this.tween || this.keys.size > 0 || !!this.drag; }
}
