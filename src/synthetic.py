"""Sentetik veri yapı taşları: arka planlar, saçak, homografi örnekleme, fotometrik bozulma.

Koordinat kuralı: `H` (3x3), düzleştirilmiş kaynak kilimin gövde pikselini (saçaklar hariç, sol üst
(0,0), sağ alt (w-1,h-1)) sentetik görüntüdeki piksele taşır. Doğru cevap köşeleri
`H @ [(0,0), (w-1,0), (w-1,h-1), (0,h-1)]` olarak hesaplanır (TL, TR, BR, BL).

Senaryolar (docs/kararlar.md K-013):
- tam: kilimin tamamı görünür, perspektif + dönme.
- kismi_kenar: yalnızca bir kenar görünür, köşe görünmez.
- orta: kilimin iç kısmı kareyi doldurur, kenar görünmez.
- zor_arka_plan: tam görünüm, desenli/benzer renkli zemin ve güçlü fotometrik bozulma.
- coklu: aynı duvarda 2-3 kilim (K-014).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import cv2
import numpy as np

EDGE_NAMES = ["ust", "sag", "alt", "sol"]  # TL-TR, TR-BR, BR-BL, BL-TL
EASY_BACKGROUNDS = ["duz", "duvar", "ahsap", "beton"]
HARD_BACKGROUNDS = ["desenli", "benzer_renk", "ahsap_koyu"]
STRENGTH = {"kolay": 0.2, "orta": 0.5, "zor": 0.9}


def item_rng(seed: int, *key: object) -> tuple[np.random.Generator, int]:
    """Global tohum + anahtardan türetilmiş, tekrarlanabilir üreteç ve tohum değeri."""
    digest = hashlib.sha256(":".join(map(str, (seed, *key))).encode()).hexdigest()
    s = int(digest[:12], 16)
    return np.random.default_rng(s), s


def body_corners(w: int, h: int) -> np.ndarray:
    return np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])


def project(H: np.ndarray, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Noktaları H ile taşır. Döner: (N,2) koordinat, (N,) w > 0 (kameranın önünde) bayrağı."""
    hom = np.hstack([pts, np.ones((len(pts), 1))]) @ H.T
    front = hom[:, 2] > 1e-9
    xy = hom[:, :2] / np.where(np.abs(hom[:, 2:]) < 1e-9, 1e-9, hom[:, 2:])
    return xy.astype(np.float32), front


# --- Arka planlar ---------------------------------------------------------------------
def fractal_noise(rng: np.random.Generator, shape: tuple[int, int], octaves: int = 4,
                  base: int = 3) -> np.ndarray:
    """0-1 aralığında yumuşak çok ölçekli gürültü (sıva, beton, leke dokusu için)."""
    h, w = shape
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = base * 2 ** o
        gh, gw = max(2, round(cells * h / max(h, w))) + 1, max(2, round(cells * w / max(h, w))) + 1
        out += amp * cv2.resize(rng.random((gh, gw)).astype(np.float32), (w, h),
                                interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= 0.5
    return cv2.normalize(out / total, None, 0, 1, cv2.NORM_MINMAX)


def _wood(rng: np.random.Generator, w: int, h: int, dark: bool) -> np.ndarray:
    tones = [(40, 70, 110), (60, 100, 150), (80, 120, 170), (50, 80, 120)]
    base = np.array(tones[rng.integers(len(tones))], np.float32) * (0.55 if dark else 1.0)
    horizontal = rng.random() < 0.5
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    across = yy if horizontal else xx  # damarlar ve tahta araları bu eksene dik
    warp = fractal_noise(rng, (h, w), 4, 2) * rng.uniform(30, 90)
    period = rng.uniform(14, 34)
    grain = 0.5 + 0.5 * np.sin(2 * np.pi * (across + warp) / period)
    plank = rng.uniform(140, 300)
    seams = (np.mod(across, plank) < 3).astype(np.float32)
    # her tahtanın tonu biraz farklı
    plank_tone = 0.9 + 0.2 * rng.random(int(max(h, w) / plank) + 2)[(across // plank).astype(int)]
    shade = (0.85 + 0.15 * grain) * plank_tone - 0.45 * seams
    shade *= 0.9 + 0.2 * fractal_noise(rng, (h, w), 2, 2)
    return np.clip(base[None, None] * shade[..., None] * (1.6 if not dark else 1.2), 0, 255)


def make_background(rng: np.random.Generator, size: tuple[int, int], kind: str,
                    kilim: np.ndarray | None = None, other: np.ndarray | None = None) -> np.ndarray:
    """`size`=(genişlik, yükseklik). `kilim`: benzer renk için, `other`: desenli zemin için."""
    w, h = size
    if kind == "duz":  # nötre yakın boya: gri ton + hafif renk sapması
        color = rng.uniform(120, 235) + rng.uniform(-18, 18, 3)
        img = color[None, None] * (0.92 + 0.08 * fractal_noise(rng, (h, w), 2, 2))[..., None]
    elif kind == "duvar":
        color = np.array([rng.uniform(200, 235)] * 3) + rng.uniform(-12, 12, 3)
        img = color[None, None] * (0.86 + 0.14 * fractal_noise(rng, (h, w), 5, 3))[..., None]
        img += rng.normal(0, 2.5, (h, w, 1))
    elif kind == "beton":
        g = rng.uniform(100, 170)
        img = np.full((h, w, 3), g, np.float32) + rng.uniform(-6, 6, 3)
        img *= (0.75 + 0.25 * fractal_noise(rng, (h, w), 6, 4))[..., None]
        img += rng.normal(0, 6, (h, w, 1))
    elif kind in ("ahsap", "ahsap_koyu"):
        img = _wood(rng, w, h, dark=kind == "ahsap_koyu")
    elif kind == "benzer_renk" and kilim is not None:
        mean = kilim.reshape(-1, 3).mean(axis=0)
        img = (mean + rng.uniform(-12, 12, 3))[None, None] * \
            (0.85 + 0.15 * fractal_noise(rng, (h, w), 4, 3))[..., None]
        img += rng.normal(0, 4, (h, w, 1))
    elif kind == "desenli" and other is not None:
        tile = other
        if rng.random() < 0.5:
            tile = cv2.rotate(tile, cv2.ROTATE_90_CLOCKWISE)
        scale = max(w / tile.shape[1], h / tile.shape[0]) * rng.uniform(1.0, 1.6)
        tile = cv2.resize(tile, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        y0 = rng.integers(0, tile.shape[0] - h + 1)
        x0 = rng.integers(0, tile.shape[1] - w + 1)
        img = tile[y0:y0 + h, x0:x0 + w].astype(np.float32) * rng.uniform(0.7, 0.95)
    else:
        return make_background(rng, size, "duvar")
    return np.clip(img, 0, 255).astype(np.uint8)


# --- Saçak ------------------------------------------------------------------------------
def add_fringe(rng: np.random.Generator, src: np.ndarray) -> tuple[np.ndarray, np.ndarray,
                                                                  tuple[int, int]]:
    """Kısa uçlara çözgü saçağı ekler. Döner: (genişletilmiş görsel, alfa 0-1, gövde ofseti (x, y)).

    Saçak doğru cevaba dahil değildir; köşe bulma yönteminin saçağa dayanıklılığını sınar.
    """
    h, w = src.shape[:2]
    vertical = h >= w  # dik kilimde saçak üst-alt, yatayda sol-sağ
    body = src if vertical else cv2.rotate(src, cv2.ROTATE_90_CLOCKWISE)
    bh, bw = body.shape[:2]
    length = int(rng.uniform(0.03, 0.07) * bh)
    ext = np.zeros((bh + 2 * length, bw, 3), np.uint8)
    alpha = np.zeros(ext.shape[:2], np.float32)
    ext[length:length + bh] = body
    alpha[length:length + bh] = 1.0
    wool = np.array([rng.uniform(180, 230)] * 3) + rng.uniform(-15, 10, 3)
    spacing = rng.uniform(5, 10)
    thick = int(rng.integers(2, 4))
    for top in (True, False):
        y_edge = length if top else length + bh - 1
        for x in np.arange(rng.uniform(0, spacing), bw, spacing):
            n = int(length * rng.uniform(0.6, 1.0))
            drift = rng.normal(0, 0.15) * n
            y_end = y_edge - n if top else y_edge + n
            color = tuple(float(c) for c in np.clip(wool * rng.uniform(0.85, 1.05), 0, 255))
            p1, p2 = (int(x), y_edge), (int(x + drift), y_end)
            cv2.line(ext, p1, p2, color, thick, cv2.LINE_AA)
            cv2.line(alpha, p1, p2, 1.0, thick, cv2.LINE_AA)
    offset = (0, length)
    if not vertical:  # geri döndür; gövde ofseti x eksenine geçer
        ext = cv2.rotate(ext, cv2.ROTATE_90_COUNTERCLOCKWISE)
        alpha = cv2.rotate(alpha, cv2.ROTATE_90_COUNTERCLOCKWISE)
        offset = (length, 0)
    return ext, alpha, offset


# --- Homografi örnekleme ------------------------------------------------------------------
def _convex(quad: np.ndarray) -> bool:
    return bool(cv2.isContourConvex(quad.reshape(-1, 1, 2).astype(np.float32)))


def _rotate(pts: np.ndarray, center: np.ndarray, deg: float) -> np.ndarray:
    t = np.deg2rad(deg)
    r = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]], np.float32)
    return (pts - center) @ r.T + center


def sample_full_view(rng: np.random.Generator, src_size: tuple[int, int],
                     canvas: tuple[int, int], difficulty: str) -> np.ndarray:
    """Kilimin tamamı karede: alan oranı, dönme ve köşe kaydırma zorluğa göre seçilir."""
    wk, hk = src_size
    W, H = canvas
    rot, jit = {"kolay": (5, (0.03, 0.10)), "orta": (15, (0.08, 0.20)),
                "zor": (15, (0.10, 0.25))}[difficulty]
    margin = 0.04 * min(W, H)
    for _ in range(500):
        area = rng.uniform(0.30, 0.65)
        a = wk / hk
        bw = np.sqrt(area * W * H * a)
        bh = bw / a
        fit = min(1.0, (W - 2 * margin) / bw, (H - 2 * margin) / bh) * rng.uniform(0.75, 0.95)
        bw, bh = bw * fit, bh * fit
        cx = rng.uniform(margin + bw / 2, W - margin - bw / 2)
        cy = rng.uniform(margin + bh / 2, H - margin - bh / 2)
        quad = np.float32([[cx - bw / 2, cy - bh / 2], [cx + bw / 2, cy - bh / 2],
                           [cx + bw / 2, cy + bh / 2], [cx - bw / 2, cy + bh / 2]])
        quad = _rotate(quad, np.float32([cx, cy]), rng.uniform(-rot, rot))
        quad += rng.uniform(-1, 1, (4, 2)) * rng.uniform(*jit) * min(bw, bh)
        inside = (quad[:, 0] > margin).all() and (quad[:, 0] < W - margin).all() and \
                 (quad[:, 1] > margin).all() and (quad[:, 1] < H - margin).all()
        if inside and _convex(quad):
            return cv2.getPerspectiveTransform(body_corners(wk, hk), quad.astype(np.float32))
    raise RuntimeError("tam görünüm homografisi bulunamadı")


def sample_window_view(rng: np.random.Generator, src_size: tuple[int, int], aspect: float,
                       mode: str) -> tuple[np.ndarray, str]:
    """Kaynakta, kameranın gördüğü dörtgeni (kare görüntünün ön-görüntüsü) örnekler.

    mode='orta': dörtgen gövdenin içinde, kenar görünmez.
    mode='kismi_kenar': dörtgen tam olarak bir kenarı keser, köşe içermez.
    Döner: (kaynak koordinatında 4 nokta TL TR BR BL, görünen kenar adı ya da "").
    """
    wk, hk = src_size
    body = body_corners(wk, hk)
    for _ in range(1000):
        edge = "" if mode == "orta" else EDGE_NAMES[rng.integers(4)]
        frac = rng.uniform(0.35, 0.7)
        ww = frac * wk
        wh = ww / aspect
        if wh > 0.8 * hk:
            wh = frac * hk
            ww = wh * aspect
        if ww > 0.9 * wk:
            continue
        x0 = rng.uniform(0.04 * wk, wk - ww - 0.04 * wk)
        y0 = rng.uniform(0.04 * hk, hk - wh - 0.04 * hk) if hk - wh > 0.08 * hk else None
        if y0 is None:
            continue
        out = rng.uniform(0.12, 0.35)  # karenin zemin kalan payı
        if edge == "ust":
            y0 = -out * wh
        elif edge == "alt":
            y0 = hk - (1 - out) * wh
        elif edge == "sol":
            x0 = -out * ww
        elif edge == "sag":
            x0 = wk - (1 - out) * ww
        quad = np.float32([[x0, y0], [x0 + ww, y0], [x0 + ww, y0 + wh], [x0, y0 + wh]])
        c = quad.mean(axis=0)
        quad = _rotate(quad, c, rng.uniform(-12, 12))
        quad += rng.uniform(-1, 1, (4, 2)) * rng.uniform(0.03, 0.12) * min(ww, wh)
        if not _convex(quad):
            continue
        # Koşulları kaynak düzleminde denetle: gövde köşesi dörtgen içinde olmamalı.
        poly = quad.reshape(-1, 1, 2)
        if any(cv2.pointPolygonTest(poly, tuple(map(float, p)), False) >= 0 for p in body):
            continue
        crossed = _crossed_edges(quad, wk, hk)
        if (mode == "orta" and not crossed) or (mode == "kismi_kenar" and crossed == [edge]):
            return quad, edge
    raise RuntimeError(f"{mode} görünümü bulunamadı")


def _crossed_edges(quad: np.ndarray, wk: int, hk: int) -> list[str]:
    """Dörtgenin içinde kalan gövde kenarları (kenar üzerinde örnek noktalarla)."""
    poly = quad.reshape(-1, 1, 2)
    corners = body_corners(wk, hk)
    out = []
    for i, name in enumerate(EDGE_NAMES):
        a, b = corners[i], corners[(i + 1) % 4]
        for t in np.linspace(0, 1, 60):
            p = a + t * (b - a)
            if cv2.pointPolygonTest(poly, (float(p[0]), float(p[1])), False) >= 0:
                out.append(name)
                break
    return out


def visibility(H: np.ndarray, src_size: tuple[int, int], canvas: tuple[int, int]
               ) -> tuple[str, list[str]]:
    """Köşe görünürlük bayrakları ("1101") ve sentetik görüntüde görünen gövde kenarları."""
    wk, hk = src_size
    W, Hc = canvas

    def inside(xy: np.ndarray, front: np.ndarray) -> np.ndarray:
        return front & (xy[:, 0] >= 0) & (xy[:, 0] < W) & (xy[:, 1] >= 0) & (xy[:, 1] < Hc)

    corners = body_corners(wk, hk)
    flags = "".join("1" if v else "0" for v in inside(*project(H, corners)))
    edges = []
    for i, name in enumerate(EDGE_NAMES):
        a, b = corners[i], corners[(i + 1) % 4]
        pts = a + np.linspace(0, 1, 80)[:, None] * (b - a)
        if inside(*project(H, pts)).any():
            edges.append(name)
    return flags, edges


# --- Bileştirme ve fotometrik bozulma ---------------------------------------------------
def composite(bg: np.ndarray, src: np.ndarray, alpha: np.ndarray, H: np.ndarray,
              rng: np.random.Generator, shadow: bool) -> np.ndarray:
    """Kaynağı H ile zemine yapıştırır. Güçlü küçültmede örtüşmeyi önlemek için önce küçültür."""
    Hc, W = bg.shape[:2]
    h, w = src.shape[:2]
    quad, _ = project(H, body_corners(w, h))
    ratio = abs(cv2.contourArea(quad)) / (w * h)
    if ratio < 0.25:
        f = float(np.sqrt(ratio) * 1.5)
        src = cv2.resize(src, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        alpha = cv2.resize(alpha, (src.shape[1], src.shape[0]), interpolation=cv2.INTER_AREA)
        H = H @ np.diag([1 / f, 1 / f, 1.0])
    warped = cv2.warpPerspective(src, H, (W, Hc), flags=cv2.INTER_LINEAR)
    a = cv2.warpPerspective(alpha, H, (W, Hc), flags=cv2.INTER_LINEAR)[..., None]
    out = bg.astype(np.float32)
    if shadow:
        k = int(max(W, Hc) * 0.02) | 1
        sh = cv2.GaussianBlur(a[..., 0], (k, k), 0)
        dx, dy = rng.integers(-k // 2, k // 2 + 1, 2)
        sh = np.roll(np.roll(sh, int(dy), axis=0), int(dx), axis=1)
        out *= (1 - rng.uniform(0.2, 0.4) * sh)[..., None]
    out = out * (1 - a) + warped.astype(np.float32) * a
    return np.clip(out, 0, 255).astype(np.uint8)


@dataclass
class Photometric:
    contrast: float
    brightness: float
    gains: list = field(default_factory=list)
    shadow: float = 0.0
    noise: float = 0.0
    blur: float = 0.0
    jpeg: int = 95

    def short(self) -> str:
        return (f"k={self.contrast:.2f};p={self.brightness:.0f};g={'/'.join(f'{g:.2f}' for g in self.gains)};"
                f"golge={self.shadow:.2f};gurultu={self.noise:.1f};bulaniklik={self.blur:.1f};jpeg={self.jpeg}")


def photometric(img: np.ndarray, rng: np.random.Generator, strength: float
                ) -> tuple[np.ndarray, Photometric]:
    """Parlaklık/kontrast, renk sıcaklığı, gölge gradyanı, gürültü, bulanıklık, JPEG."""
    s = strength
    p = Photometric(contrast=1 + rng.uniform(-0.25, 0.25) * s,
                    brightness=rng.uniform(-30, 30) * s,
                    gains=list(1 + rng.uniform(-0.1, 0.1, 3) * s),
                    shadow=rng.uniform(0, 0.5) * s, noise=rng.uniform(0, 8) * s,
                    blur=rng.uniform(0, 1.6) * s, jpeg=int(95 - rng.uniform(0, 40) * s))
    h, w = img.shape[:2]
    out = img.astype(np.float32)
    out = (out - 128) * p.contrast + 128 + p.brightness
    out *= np.array(p.gains, np.float32)[None, None]
    if p.shadow > 0.01:
        t = np.deg2rad(rng.uniform(0, 360))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ramp = (xx * np.cos(t) + yy * np.sin(t))
        ramp = (ramp - ramp.min()) / max(float(np.ptp(ramp)), 1.0)
        out *= (1 - p.shadow * ramp)[..., None]
    if p.noise > 0.1:
        out += rng.normal(0, p.noise, out.shape)
    out = np.clip(out, 0, 255).astype(np.uint8)
    if p.blur > 0.3:
        out = cv2.GaussianBlur(out, (0, 0), p.blur)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, p.jpeg])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR), p
