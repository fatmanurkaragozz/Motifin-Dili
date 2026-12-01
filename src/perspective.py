"""Aşama 1: Perspektif düzeltme (kararlar K-013, K-014).

Üç mod:
- Mod A (köşe): kilimin dört köşesi bulunur, homografi ile düz karşıdan görünüme çevrilir.
- Mod B (kaybolma noktası): köşe görünmeyen fotoğraflarda desen çizgilerinden perspektif.
  Süre sınırlı; uygulanmazsa raporda sınırlama.
- Mod C (döndürme): köşe görünmüyorsa yalnızca dokuma ekseni yatay/dikey hizalanır.

Mod A yöntemi:
- Aday dörtgenler: (a) doku + zemin rengi maskesi (src/scene.py), (b) isteğe bağlı GrabCut.
- Her aday için akla yatkınlık denetimi: dışbükey, alan oranı, iç açılar, görüntü sınırına
  dayanan köşe sayısı.
- Adaylar kenar kontrastıyla puanlanır: dörtgen kenarı boyunca iç ve dış şerit arasındaki Lab
  renk farkı. En yüksek puanlı aday seçilir.
- Uygun aday yoksa Mod C'ye geçilir; son çare elle köşe seçimi.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from src.io_utils import resize_max_side


@dataclass
class CornerResult:
    corners: np.ndarray | None   # (4, 2) orijinal koordinat, TL TR BR BL; Mod A değilse None
    method: str                  # "maske", "grabcut" ya da "yok"
    score: float                 # kenar kontrastı (ortalama ΔE); yüksek = belirgin sınır
    reason: str                  # neden reddedildi / seçildi (rapor için)


def quad_check(quad: np.ndarray, shape: tuple[int, int], border_tol: float = 0.012
               ) -> tuple[bool, str]:
    """Dörtgenin kilim sınırı olarak akla yatkın olup olmadığını denetler."""
    h, w = shape[:2]
    q = order_corners(quad)
    if not cv2.isContourConvex(q.reshape(-1, 1, 2)):
        return False, "dışbükey değil"
    area = cv2.contourArea(q) / (w * h)
    if not 0.04 < area < 0.995:
        return False, f"alan oranı {area:.2f}"
    for i in range(4):
        a, b, c = q[i - 1], q[i], q[(i + 1) % 4]
        v1, v2 = a - b, c - b
        ang = np.degrees(np.arccos(np.clip(v1 @ v2 / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9),
                                           -1, 1)))
        if not 25 < ang < 155:
            return False, f"iç açı {ang:.0f}°"
    tol = border_tol * max(h, w)
    on_border = int(np.sum((q[:, 0] < tol) | (q[:, 1] < tol) | (q[:, 0] > w - 1 - tol)
                           | (q[:, 1] > h - 1 - tol)))
    if on_border >= 2:
        return False, f"{on_border} köşe görüntü sınırında (kilim kadrajı aşıyor olabilir)"
    return True, "uygun"


def edge_contrast(lab: np.ndarray, quad: np.ndarray, band: float = 0.012, samples: int = 40
                  ) -> float:
    """Dörtgen kenarları boyunca iç ve dış şerit arasındaki ortalama Lab farkı (ΔE).

    `lab` önceden bulanıklaştırılmış float Lab görüntüdür. Dış şeridi görüntü dışında kalan
    noktalar sayılmaz.
    """
    h, w = lab.shape[:2]
    q = order_corners(quad).astype(np.float64)
    c = q.mean(axis=0)
    d = band * max(h, w)
    per_edge = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        t = np.linspace(0.1, 0.9, samples)[:, None]
        pts = a + t * (b - a)
        n = np.array([-(b - a)[1], (b - a)[0]])
        n /= np.linalg.norm(n) + 1e-9
        if (pts.mean(axis=0) - c) @ n < 0:
            n = -n                                   # dışa bakan normal
        inner, outer = pts - n * d, pts + n * d
        ok = ((outer[:, 0] >= 0) & (outer[:, 0] < w) & (outer[:, 1] >= 0) & (outer[:, 1] < h)
              & (inner[:, 0] >= 0) & (inner[:, 0] < w) & (inner[:, 1] >= 0) & (inner[:, 1] < h))
        if ok.sum() < samples // 4:
            continue
        ii, oo = inner[ok].astype(int), outer[ok].astype(int)
        diff = np.linalg.norm(lab[ii[:, 1], ii[:, 0]] - lab[oo[:, 1], oo[:, 0]], axis=1)
        per_edge.append(float(np.median(diff)))
    return float(np.mean(per_edge)) if per_edge else 0.0


def _grabcut_quad(small: np.ndarray, init_mask: np.ndarray | None, iters: int = 4
                  ) -> np.ndarray | None:
    """GrabCut ön plan maskesinden dörtgen. Başlangıç: varsa maske, yoksa kenardan %4 içerisi."""
    from src.scene import corners_from_contour  # döngüsel içe aktarmayı önle

    h, w = small.shape[:2]
    gc = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    if init_mask is not None and init_mask.any():
        gc[cv2.dilate(init_mask, np.ones((15, 15), np.uint8)) > 0] = cv2.GC_PR_FGD
        gc[cv2.erode(init_mask, np.ones((31, 31), np.uint8)) > 0] = cv2.GC_FGD
    else:
        m = int(0.04 * max(h, w))
        gc[m:h - m, m:w - m] = cv2.GC_PR_FGD
    b = max(2, int(0.01 * max(h, w)))
    border = np.zeros((h, w), bool)
    border[:b], border[-b:], border[:, :b], border[:, -b:] = True, True, True, True
    gc[border & (gc != cv2.GC_FGD)] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(small, gc, None, bgd, fgd, iters, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    fg = np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8) * 255
    k = max(3, int(0.015 * max(h, w))) | 1
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg)
    if n < 2:
        return None
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    cnts, _ = cv2.findContours(((lab == big) * 255).astype(np.uint8), cv2.RETR_EXTERNAL,
                               cv2.CHAIN_APPROX_NONE)
    return corners_from_contour(max(cnts, key=cv2.contourArea))


def refine_quad(small: np.ndarray, quad: np.ndarray, margin: float = 0.15, size: int = 500,
                frac_thr: float = 0.15, bg_level: float = 0.35, max_in: float | None = 0.10
                ) -> np.ndarray | None:
    """Kenarları "zemin soyma" ile iyileştirir: saçakları dışarıda bırakır, kaçan bordürü ekler.

    1. Dörtgen, çevresinde `margin` payıyla kanonik dikdörtgene düzleştirilir.
    2. Zemin rengi pay bölgesinden (pay görüntü dışındaysa görüntünün dış şeridinden) alınır;
       zemine Lab uzaklığı eşiğin altındaki pikseller "zemin benzeri" sayılır.
    3. Her kenarda dışarıdan içeri taranır; zemin benzeri oranı `frac_thr` altına düşüp birkaç satır
       öyle kalan ilk çizgi kilim kenarıdır. Saçak bölgesinde iplik aralarından zemin görünür, oran
       yüksek kalır; gövdede sıfıra iner.
    `bg_level`: zemin-benzeri eşiği, zemin (0) ile kilim içi (1) uzaklıkları arasında.
    `max_in`: bir kenarın içeri kayabileceği en büyük oran (kilim boyuna göre); aşılırsa kenar
    yerinde bırakılır (açık renkli bordür zemin sanılıp içeri dalınmasın). Görüntü çerçevesinden
    başlayan aday için None verilir.
    Kontrast yetersizse None döner.
    """
    h, w = small.shape[:2]
    q = order_corners(quad).astype(np.float32)
    qw = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2
    qh = (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
    k = size / max(qw, qh, 1)
    Wc, Hc = max(int(qw * k), 20), max(int(qh * k), 20)
    mx, my = int(margin * Wc), int(margin * Hc)
    dst = np.float32([[mx, my], [mx + Wc, my], [mx + Wc, my + Hc], [mx, my + Hc]])
    Hm = cv2.getPerspectiveTransform(q, dst)
    out_size = (Wc + 2 * mx, Hc + 2 * my)
    lab_img = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
    lab = cv2.warpPerspective(lab_img, Hm, out_size, flags=cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(np.ones((h, w), np.uint8), Hm, out_size, flags=cv2.INTER_NEAREST) > 0

    ring = np.zeros(valid.shape, bool)
    ring[:my // 2], ring[-(my // 2):], ring[:, :mx // 2], ring[:, -(mx // 2):] = True, True, True, True
    ring &= valid
    if ring.sum() > 0.05 * (2 * mx * out_size[1] + 2 * my * out_size[0]) / 2:
        bg_samples = lab[ring]
    else:                                   # pay görüntü dışında: görüntünün dış şeridi
        b = max(2, int(0.03 * min(h, w)))
        bg_samples = np.concatenate([lab_img[:b].reshape(-1, 3), lab_img[-b:].reshape(-1, 3),
                                     lab_img[:, :b].reshape(-1, 3), lab_img[:, -b:].reshape(-1, 3)])
    bg = np.median(bg_samples, axis=0)
    dist = np.linalg.norm(lab - bg, axis=2)
    inner = dist[my + Hc // 5: my + 4 * Hc // 5, mx + Wc // 5: mx + 4 * Wc // 5]
    d_bg = float(np.median(np.linalg.norm(bg_samples - bg, axis=1)))
    d_in = float(np.median(inner))
    if d_in - d_bg < 8:                      # zemin ve kilim ayırt edilemiyor
        return None
    bg_like = (dist < d_bg + bg_level * (d_in - d_bg)) & valid

    run = max(2, int(0.01 * max(Wc, Hc)))

    def scan(lines: np.ndarray, valid_lines: np.ndarray) -> int | None:
        """lines: (n, L) zemin-benzeri, dışarıdan içeri sıralı. İlk kalıcı düşüşün indeksi."""
        cnt = valid_lines.sum(axis=1)
        frac = np.where(cnt > 0.3 * lines.shape[1], lines.sum(axis=1) / np.maximum(cnt, 1), np.nan)
        below = frac < frac_thr
        start = int(np.argmax(~np.isnan(frac))) if (~np.isnan(frac)).any() else 0
        for i in range(start, len(frac) - run):
            if below[i:i + run].all():
                return i
        return None

    xs = slice(mx + Wc // 10, mx + 9 * Wc // 10)
    ys = slice(my + Hc // 10, my + 9 * Hc // 10)
    depth_y, depth_x = my + int(0.35 * Hc), mx + int(0.35 * Wc)
    top = scan(bg_like[:depth_y, xs], valid[:depth_y, xs])
    bot = scan(bg_like[::-1][:depth_y, xs], valid[::-1][:depth_y, xs])
    left = scan(bg_like[ys, :depth_x].T, valid[ys, :depth_x].T)
    right = scan(bg_like[ys, ::-1][:, :depth_x].T, valid[ys, ::-1][:, :depth_x].T)
    if None in (top, bot, left, right):
        return None
    if max_in is not None:                   # kenar başına içeri kayma sınırı
        top = top if top - my <= max_in * Hc else my
        bot = bot if bot - my <= max_in * Hc else my
        left = left if left - mx <= max_in * Wc else mx
        right = right if right - mx <= max_in * Wc else mx
    y0, y1 = top, out_size[1] - 1 - bot
    x0, x1 = left, out_size[0] - 1 - right
    if x1 - x0 < 0.3 * Wc or y1 - y0 < 0.3 * Hc:
        return None
    rect = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(rect, np.linalg.inv(Hm)).reshape(4, 2)


def snap_edges(small: np.ndarray, quad: np.ndarray, margin: float = 0.15, size: int = 500,
               band: float = 0.12, peak_ratio: float = 0.5) -> np.ndarray | None:
    """Her kenarı en dıştaki güçlü DÜZ kenar çizgisine oturtur.

    Dörtgen payıyla kanonik görünüme düzleştirilir. Kenara paralel her çizgi için işaretli
    gradyanın ortalamasının mutlak değeri hesaplanır: düz bir sınır (son atkı sırası, duvar kenarı)
    tutarlı işaret verir ve güçlü tepe oluşturur; saçak uçları ve doku birbirini götürür.
    İlk kenarın ±`band` (kilim boyuna oranla) çevresindeki tepelerden, en yüksek tepenin
    `peak_ratio` katını geçen EN DIŞTAKİ seçilir.
    """
    h, w = small.shape[:2]
    q = order_corners(quad).astype(np.float32)
    qw = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2
    qh = (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
    k = size / max(qw, qh, 1)
    Wc, Hc = max(int(qw * k), 20), max(int(qh * k), 20)
    mx, my = int(margin * Wc), int(margin * Hc)
    dst = np.float32([[mx, my], [mx + Wc, my], [mx + Wc, my + Hc], [mx, my + Hc]])
    Hm = cv2.getPerspectiveTransform(q, dst)
    out_size = (Wc + 2 * mx, Hc + 2 * my)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = cv2.GaussianBlur(cv2.warpPerspective(gray, Hm, out_size, flags=cv2.INTER_LINEAR), (0, 0), 1.0)
    valid = cv2.warpPerspective(np.ones((h, w), np.uint8), Hm, out_size, flags=cv2.INTER_NEAREST) > 0
    valid = cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)

    def profile(grad: np.ndarray, vmask: np.ndarray) -> np.ndarray:
        """Satır başına |ortalama işaretli gradyan|; geçerli piksel azsa 0."""
        cnt = vmask.sum(axis=1)
        mean = np.where(vmask, grad, 0).sum(axis=1) / np.maximum(cnt, 1)
        return np.where(cnt > 0.5 * grad.shape[1], np.abs(mean), 0.0)

    xs = slice(mx + Wc // 10, mx + 9 * Wc // 10)
    ys = slice(my + Hc // 10, my + 9 * Hc // 10)
    p_rows = profile(gy[:, xs], valid[:, xs])            # üst/alt kenarlar
    p_cols = profile(gx[ys, :].T, valid[ys, :].T)        # sol/sağ kenarlar

    def pick(p: np.ndarray, center: int, span: int, outward: int) -> int:
        lo, hi = max(1, center - span), min(len(p) - 2, center + span)
        seg = p[lo:hi + 1]
        if seg.max() <= 0:
            return center
        peaks = [i for i in range(lo, hi + 1) if p[i] >= p[i - 1] and p[i] >= p[i + 1]
                 and p[i] >= peak_ratio * seg.max()]
        if not peaks:
            return center
        return min(peaks) if outward < 0 else max(peaks)

    y0 = pick(p_rows, my, int(band * Hc), -1)
    y1 = pick(p_rows, my + Hc, int(band * Hc), +1)
    x0 = pick(p_cols, mx, int(band * Wc), -1)
    x1 = pick(p_cols, mx + Wc, int(band * Wc), +1)
    if x1 - x0 < 0.5 * Wc or y1 - y0 < 0.5 * Hc:
        return None
    rect = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(rect, np.linalg.inv(Hm)).reshape(4, 2)


REFINE_MODES = ("yok", "her_zaman", "kontrast", "duz_kenar", "duz_kenar_kontrast")


def find_corners(image: np.ndarray, max_side: int = 1000, use_grabcut: bool = False,
                 refine: str = "duz_kenar_kontrast", frame_peel: bool = False) -> CornerResult:
    """Kilimin 4 köşesini otomatik bulur (Mod A).

    Adaylar: maske bölgeleri (en büyük 2), gerekirse görüntü çerçevesinden zemin soyma ve GrabCut.
    `refine` (kenar iyileştirme, `refine_quad`):
    - "yok": ham maske dörtgeni.
    - "her_zaman": iyileştirilmiş dörtgen denetimden geçerse her zaman onu kullan.
    - "kontrast": iyileştirilmiş dörtgeni yalnızca kenar kontrastını en az %5 artırıyorsa kullan.
    - "duz_kenar": kenarları en dıştaki güçlü düz çizgiye oturt (`snap_edges`).
    - "duz_kenar_kontrast": düz kenar sonucu yalnızca kenar kontrastı ham dörtgenden düşük değilse.
    Ham dörtgen her zaman yedektir. `frame_peel`: hiçbir maske adayı geçmezse görüntü çerçevesinden
    zemin soyma denenir (gerçek fotoğraflarda kadrajı aşan kilimde yanlış Mod A ürettiği için
    varsayılan kapalı). Uygun dörtgen yoksa `corners=None` (Mod C).
    """
    from src.scene import find_kilims, foreground_mask  # döngüsel içe aktarmayı önle

    assert refine in REFINE_MODES, refine
    small, s = resize_max_side(image, max_side)
    h, w = small.shape[:2]
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 2), cv2.COLOR_BGR2LAB).astype(np.float32)
    reasons: list[str] = []
    passed: list[CornerResult] = []

    def consider(method: str, quad: np.ndarray | None) -> CornerResult | None:
        if quad is None:
            return None
        ok, why = quad_check(quad, small.shape)
        if not ok:
            reasons.append(f"{method}: {why}")
            return None
        return CornerResult(order_corners(quad), method, edge_contrast(lab, quad), f"{method}: {why}")

    def refined_of(quad: np.ndarray, max_in: float | None) -> np.ndarray | None:
        rq = refine_quad(small, quad, max_in=max_in)
        if rq is None:
            return None
        rq2 = refine_quad(small, rq, max_in=max_in)    # ikinci geçiş: daha doğru kanonik görünüm
        return rq2 if rq2 is not None else rq

    regions = find_kilims(small, max_side=max_side)
    for r in sorted(regions, key=lambda r: -r.bbox[2] * r.bbox[3])[:2]:
        raw = consider("maske", r.corners)
        if refine in ("duz_kenar", "duz_kenar_kontrast"):
            sq = snap_edges(small, r.corners)
            ref = consider("maske+duz_kenar", snap_edges(small, sq) if sq is not None else None)
        else:
            ref = consider("maske+soyma", refined_of(r.corners, 0.10)) if refine != "yok" else None
        margin = 1.0 if refine == "duz_kenar_kontrast" else 1.05
        if ref is not None and (refine in ("her_zaman", "duz_kenar") or raw is None
                                or ref.score >= margin * raw.score):
            passed.append(ref)
        elif raw is not None:
            passed.append(raw)
    if not passed and refine != "yok" and frame_peel:
        frame = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
        cand = consider("cerceve+soyma", refined_of(frame, None))
        if cand is not None:
            passed.append(cand)
    if use_grabcut:
        gsmall, gs = resize_max_side(small, 600)
        init = None
        if regions:
            init = cv2.resize(foreground_mask(small), (gsmall.shape[1], gsmall.shape[0]),
                              interpolation=cv2.INTER_NEAREST)
        q = _grabcut_quad(gsmall, init)
        cand = consider("grabcut", q / gs if q is not None else None)
        if cand is not None:
            passed.append(cand)
    if not passed:
        return CornerResult(None, "yok", 0.0, "; ".join(reasons) or "aday bulunamadı")
    best = max(passed, key=lambda c: c.score)
    return CornerResult(best.corners / s, best.method, best.score, best.reason)


def order_corners(points: np.ndarray) -> np.ndarray:
    """Dört noktayı TL, TR, BR, BL sırasına dizer.

    Noktalar ağırlık merkezi etrafındaki açıya göre saat yönünde sıralanır, sonra x+y'si en küçük
    olan (sol üst) başa alınır. Basit toplam/fark yöntemi 45° civarı dönmelerde karışır.
    """
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
    pts = pts[np.argsort(angles)]  # görüntü koordinatında (y aşağı) artan açı = saat yönü
    start = int(np.argmin(pts.sum(axis=1)))
    return np.roll(pts, -start, axis=0)


def select_corners_manual(image: np.ndarray, cache_path: Path | None = None,
                          start: np.ndarray | None = None) -> np.ndarray | None:
    """Köşeleri pencerede elle seçtirir (src/corner_ui.py). Önbellek varsa pencere açılmaz.

    Başlangıç: `start` (ör. otomatik öneri) ya da görüntünün köşeleri. Seçim `cache_path`'e JSON
    olarak yazılır. Kullanıcı atlar ya da çıkarsa None döner.
    """
    import json

    from src.corner_ui import WINDOW, edit  # döngüsel içe aktarmayı önle

    if cache_path is not None and Path(cache_path).exists():
        return np.float32(json.loads(Path(cache_path).read_text(encoding="utf-8"))["koseler"])
    h, w = image.shape[:2]
    full = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    init = order_corners(start) if start is not None else full
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    action, pts = edit(image, init, init.copy(), "elle kose secimi")
    cv2.destroyWindow(WINDOW)
    if action != "tamam":
        return None
    if cache_path is not None:
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        Path(cache_path).write_text(json.dumps({"koseler": pts.tolist()}), encoding="utf-8")
    return pts


def rectify(image: np.ndarray, corners: np.ndarray,
            out_size: tuple[int, int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Köşelerden homografi hesaplayıp görseli düzeltir.

    Hedef en-boy oranı karşılıklı kenar uzunluklarının ortalamasından alınır.
    Dönüş: (düzeltilmiş görsel, 3x3 homografi matrisi).
    """
    tl, tr, br, bl = order_corners(corners)
    if out_size is None:
        w = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
        h = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
        out_size = (max(int(round(w)), 1), max(int(round(h)), 1))
    w, h = out_size
    dst = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    H = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), dst)
    warped = cv2.warpPerspective(image, H, (w, h), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
    return warped, H


def corner_error(predicted: np.ndarray, truth: np.ndarray) -> float:
    """Sıralı köşeler arasındaki ortalama Öklid hatası (piksel)."""
    a, b = order_corners(predicted), order_corners(truth)
    return float(np.linalg.norm(a - b, axis=1).mean())


# --- Mod C: döndürme ---------------------------------------------------------------------
def _profile_score(gray: np.ndarray, angle: float, crop: int) -> float:
    """Döndürülmüş görüntünün merkez karesinde satır ve sütun ortalamalarının varyansı."""
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_LINEAR)
    y0, x0 = (h - crop) // 2, (w - crop) // 2
    c = rot[y0:y0 + crop, x0:x0 + crop]
    return float(c.mean(axis=1).var() + c.mean(axis=0).var())


def estimate_rotation(image: np.ndarray, size: int = 400, prior_ratio: float = 0.4
                      ) -> tuple[float, float]:
    """Dokuma eksenlerinin yataydan sapma açısını (derece, [-45, 45)) ve güveni kestirir.

    İzdüşüm profili yöntemi: kilimin bantları ve bordürleri dokuma eksenine paraleldir. Görüntü
    -45..45° aralığında döndürülür; merkez karedeki satır ve sütun ortalamalarının varyansı en
    büyük olan açı seçilir (1° kaba tarama + 0,1° ince tarama). Gradyan yönü histogramı JPEG
    bloklarına (0°) ve baklava motiflerine (45°) takıldığı için bırakıldı.
    Güven: en iyi skorun tüm açıların medyanına oranı.
    `angle` görüntüyü düzeltmek için `rotate_image(image, angle)` ile kullanılır.
    """
    small, _ = resize_max_side(image, size)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.5)
    crop = int(min(gray.shape) / np.sqrt(2)) - 2       # her açıda tuval içinde kalan kare
    coarse = np.arange(-45, 45, 1.0)
    scores = np.array([_profile_score(gray, a, crop) for a in coarse])
    # Yerel tepeler (dairesel). Baklava kafesleri çapraz yönde de güçlü tepe verir; kamera kabaca
    # kilime hizalı tutulduğu varsayımıyla, en iyi skorun `prior_ratio` katını geçen tepelerden
    # 0°'ye en yakını seçilir (sınırlama: 30°'den çok döndürülmüş kilimde yanılabilir).
    n = len(scores)
    peaks = [i for i in range(n) if scores[i] >= scores[i - 1] and scores[i] >= scores[(i + 1) % n]]
    strong = [i for i in peaks if scores[i] >= prior_ratio * scores.max()]
    best = coarse[min(strong, key=lambda i: abs(coarse[i]))]
    fine = np.arange(best - 1, best + 1.01, 0.1)
    fine_scores = [_profile_score(gray, a, crop) for a in fine]
    angle = float(fine[int(np.argmax(fine_scores))])
    angle = ((angle + 45) % 90) - 45
    confidence = float(max(fine_scores) / (np.median(scores) + 1e-9))
    return angle, confidence


def _max_inscribed(w: int, h: int, angle_deg: float) -> tuple[int, int]:
    """`angle` kadar döndürülmüş w×h görüntünün içine sığan en büyük eksene hizalı dikdörtgen."""
    a = np.radians(angle_deg)
    sin_a, cos_a = abs(np.sin(a)), abs(np.cos(a))
    long_side, short_side = (w, h) if w >= h else (h, w)
    if short_side <= 2 * sin_a * cos_a * long_side or abs(sin_a - cos_a) < 1e-10:
        x = 0.5 * short_side
        wr, hr = (x / sin_a, x / cos_a) if w >= h else (x / cos_a, x / sin_a)
    else:
        cos_2a = cos_a * cos_a - sin_a * sin_a
        wr, hr = (w * cos_a - h * sin_a) / cos_2a, (h * cos_a - w * sin_a) / cos_2a
    return int(wr), int(hr)


def rotate_image(image: np.ndarray, angle: float, crop: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Görüntüyü `angle` derece döndürür. Dönüş: (görüntü, 3x3 dönüşüm, orijinal → çıktı).

    `crop=True`: dönme sonrası boş köşeler kalmasın diye içe sığan en büyük dikdörtgene kırpılır.
    """
    h, w = image.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    if crop:
        nw, nh = _max_inscribed(w, h, angle)
        nw, nh = max(nw, 1), max(nh, 1)
    M[0, 2] += nw / 2 - w / 2
    M[1, 2] += nh / 2 - h / 2
    out = cv2.warpAffine(image, M, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return out, np.vstack([M, [0, 0, 1]])
