"""Motifin Dili web sunucusu: sanal kilim müzesi + "kilimini yorumlat" API'si (kararlar K-025).

Çalıştırma (yerel demo; telefon aynı Wi-Fi'dan http://<dizüstü-IP>:8000 ile bağlanır):
    uvicorn server.app:app --host 0.0.0.0 --port 8000

Uç noktalar:
- GET  /api/saglik                       sunucu hazır mı (uyku sonrası uyandırma için)
- GET  /api/kilimler                     müzedeki kilimler (web/data/kilims.json)
- GET  /api/kilimler/{id}                tek kilim
- POST /api/analiz                       görsel yükle → otomatik köşe önerisi + analiz_id
- POST /api/analiz/{id}/tamamla          köşeler (ya da döndürme) ile tam işlem hattı → sonuç
- GET  /api/analiz/{id}/dosya/{ad}       geçici sonuç dosyaları (yalnız izinli adlar)
- DELETE /api/analiz/{id}                sonuçları hemen sil
- GET  /                                 web arayüzü (web/)

Gizlilik ve güvenlik:
- Giriş yok, geçmiş tutulmaz. Yüklenen görsel sistemin geçici klasöründe işlenir; en geç TTL (15 dk)
  sonra ya da DELETE ile silinir. Görsel içeriği günlüğe yazılmaz.
- Yalnız görsel kabul edilir: en çok 10 MB ve 50 megapiksel (sıkıştırma bombasına karşı başlıktan denetlenir).
- Dosya uç noktası yalnız izinli adları sunar (klasör dışına çıkılamaz).
- Ağır işlemler sırayla çalışır (kilit); makine aşırı yüklenmez. Aynı anda en çok AZAMI_ANALIZ analiz tutulur.

Ayrı sunucuda yayın (K-027): arayüz GitHub Pages'te, bu API Hugging Face Spaces'te çalışır.
- IZINLI_KOKENLER: tarayıcıdan çağrıya izin verilen adresler, virgülle ayrılmış
  (ör. "https://fatmanurkaragozz.github.io"). Boşsa yalnız aynı adresten çağrılabilir (yerel demo).
- AZAMI_ANALIZ: aynı anda tutulan en çok analiz (varsayılan 20).
- MUZE_ADRESI: yalnız API çalışırken (web/ yoksa) tanıtım sayfasında gösterilen müze bağlantısı.
"""
from __future__ import annotations

import html
import io
import json
import os
import shutil
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

import run_pipeline
from src import perspective, scene
from src.config import PipelineConfig
from src.io_utils import resize_max_side
from src.knowledge import load_knowledge_base

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
KILIMS_JSON = WEB_DIR / "data" / "kilims.json"
TMP_ROOT = Path(tempfile.gettempdir()) / "motifin_dili_analiz"
TTL_SECONDS = 15 * 60
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_SIDE = 2000
ALLOWED_FILES = {"02_duzeltilmis.png", "08_motifler.png", "09_yeniden.png", "09_yeniden.svg", "05_palet.png"}
MOTIF_OZNITELIK = os.environ.get("MOTIF_OZNITELIK", "klasik")   # kullanıcı kararıyla değiştirilebilir (K-024)
IZINLI_KOKENLER = [o.strip().rstrip("/") for o in os.environ.get("IZINLI_KOKENLER", "").split(",") if o.strip()]
AZAMI_ANALIZ = int(os.environ.get("AZAMI_ANALIZ", "20"))
UPLOAD_WARNING = ("Motifler otomatik tanındı; yaklaşık her iki tahminden biri doğru. Yorumlar kaynaklarda geçen "
                  "yorumlardır, kesin anlam değildir.")

@asynccontextmanager
async def _lifespan(_app):
    shutil.rmtree(TMP_ROOT, ignore_errors=True)       # önceki oturumdan kalan geçici dosyalar
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    yield
    for a in list(_analyses.values()):                # kapanışta tüm geçici sonuçları sil
        shutil.rmtree(a["dir"], ignore_errors=True)
    _analyses.clear()


app = FastAPI(title="Motifin Dili", docs_url=None, redoc_url=None, lifespan=_lifespan)
_lock = threading.Lock()                 # ağır işlemler sırayla
if IZINLI_KOKENLER:                      # yalnız listedeki sitelerden tarayıcı çağrısı; çerez/kimlik yok
    app.add_middleware(CORSMiddleware, allow_origins=IZINLI_KOKENLER, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type"], allow_credentials=False, max_age=600)


@app.middleware("http")
async def _no_stale_cache(request, call_next):
    """Tarayıcı her açılışta dosyanın değişip değişmediğini sorar (ETag ile; değişmediyse yeniden indirmez).
    Böylece arayüz güncellendiğinde eski JavaScript/CSS önbellekte kalmaz."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response
_analyses: dict[str, dict] = {}          # analiz_id → {"dir", "t", "w", "h"}


# --- yardımcılar ------------------------------------------------------------------------------------
def _cleanup(now: float | None = None) -> None:
    """Süresi dolan analizleri siler."""
    now = time.time() if now is None else now
    for aid in [a for a, v in _analyses.items() if now - v["t"] > TTL_SECONDS]:
        shutil.rmtree(_analyses.pop(aid)["dir"], ignore_errors=True)


def _get(aid: str) -> dict:
    _cleanup()
    if aid not in _analyses:
        raise HTTPException(404, "Analiz bulunamadı ya da süresi doldu; görseli yeniden yükleyin.")
    return _analyses[aid]


def _decode_upload(data: bytes) -> np.ndarray:
    """Yalnız gerçek görselleri kabul eder; boyutu açmadan önce başlıktan denetler."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
    except Exception:
        raise HTTPException(415, "Dosya bir görsel olarak okunamadı.")
    if w * h > MAX_PIXELS:
        raise HTTPException(413, "Görsel çözünürlüğü çok yüksek (en çok 50 megapiksel).")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(415, "Görsel çözülemedi.")
    img, _ = resize_max_side(img, MAX_SIDE)
    return img


def _suggest_corners(image: np.ndarray) -> tuple[list | None, int]:
    """İşlem hattıyla aynı sıra: sahne ayrıştırma (en büyük kilim) → köşe bulma. Dönüş: (köşeler, kilim sayısı)."""
    regions = [r for r in scene.find_kilims(image) if perspective.quad_check(r.corners, image.shape)[0]]
    if regions:
        best = max(regions, key=lambda r: r.bbox[2] * r.bbox[3])
        return perspective.order_corners(best.corners).round(1).tolist(), len(regions)
    res = perspective.find_corners(image, PipelineConfig().max_side_corners)
    if res.corners is not None:
        return perspective.order_corners(res.corners).round(1).tolist(), 1
    return None, 0


def _load_kilims() -> dict:
    if not KILIMS_JSON.exists():
        raise HTTPException(503, "Müze verisi yok; önce scripts/export_museum.py çalıştırın.")
    return json.loads(KILIMS_JSON.read_text(encoding="utf-8"))


# --- müze -------------------------------------------------------------------------------------------
@app.get("/api/saglik")
def saglik():
    return {"durum": "hazir", "oznitelik": MOTIF_OZNITELIK}


@app.get("/api/kilimler")
def kilimler():
    return _load_kilims()


@app.get("/api/kilimler/{kid}")
def kilim(kid: str):
    for k in _load_kilims()["kilimler"]:
        if k["id"] == kid:
            return k
    raise HTTPException(404, "Kilim bulunamadı.")


# --- kilimini yorumlat ------------------------------------------------------------------------------
@app.post("/api/analiz")
async def analiz_baslat(gorsel: UploadFile = File(...)):
    _cleanup()
    if len(_analyses) >= AZAMI_ANALIZ:
        raise HTTPException(503, "Sunucu şu an çok yoğun; birkaç dakika sonra yeniden dene.")
    if not (gorsel.content_type or "").startswith("image/"):
        raise HTTPException(415, "Yalnız görsel dosyası yüklenebilir.")
    data = await gorsel.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Dosya 10 MB'tan büyük.")
    image = _decode_upload(data)
    aid = uuid.uuid4().hex
    d = TMP_ROOT / aid
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / "girdi.png"), image)

    def work():
        with _lock:
            return _suggest_corners(image)
    corners, n = await run_in_threadpool(work)
    h, w = image.shape[:2]
    _analyses[aid] = {"dir": d, "t": time.time(), "w": w, "h": h}
    auto = corners is not None
    if not auto:                                     # düzenleyici için başlangıç dörtgeni (%10 içeride)
        mx, my = 0.1 * w, 0.1 * h
        corners = [[mx, my], [w - mx, my], [w - mx, h - my], [mx, h - my]]
    return {"analiz_id": aid, "genislik": w, "yukseklik": h, "koseler": corners,
            "otomatik": auto, "kilim_sayisi": n, "gorsel": f"/api/analiz/{aid}/girdi"}


@app.get("/api/analiz/{aid}/girdi")
def analiz_girdi(aid: str):
    return FileResponse(_get(aid)["dir"] / "girdi.png", media_type="image/png")


class Tamamla(BaseModel):
    koseler: list[list[float]] | None = None
    dondur: bool = False


@app.post("/api/analiz/{aid}/tamamla")
async def analiz_tamamla(aid: str, body: Tamamla):
    a = _get(aid)
    corners = None
    if not body.dondur:
        if not body.koseler or len(body.koseler) != 4 or any(len(p) != 2 for p in body.koseler):
            raise HTTPException(422, "Dört köşe (x, y) gerekli ya da 'dondur' seçilmeli.")
        corners = np.array(body.koseler, np.float64)
        pad = 0.5 * max(a["w"], a["h"])              # köşe kadraj dışında olabilir, ama makul ölçüde
        if not np.isfinite(corners).all() or (corners < -pad).any() or (corners[:, 0] > a["w"] + pad).any() \
                or (corners[:, 1] > a["h"] + pad).any():
            raise HTTPException(422, "Köşeler görselin çok dışında.")
    image = cv2.imread(str(a["dir"] / "girdi.png"))
    out = a["dir"] / "sonuc"
    shutil.rmtree(out, ignore_errors=True)

    def work():
        with _lock:
            return run_pipeline.run(image, out, corners=corners, rotate=body.dondur, single=True,
                                    motif_oznitelik=MOTIF_OZNITELIK, verbose=False)
    try:
        await run_in_threadpool(work)
    except Exception as exc:                          # kullanıcıya anlaşılır hata, ayrıntı günlüğe
        raise HTTPException(500, f"Görsel işlenemedi: {type(exc).__name__}")
    a["t"] = time.time()
    rd = lambda name: json.loads((out / name).read_text(encoding="utf-8")) if (out / name).exists() else {}  # noqa: E731
    persp, motif, quant, recon = rd("perspektif.json"), rd("motifler.json"), rd("kuantalama.json"), rd("yeniden.json")
    kb = load_knowledge_base()
    W, H = (recon.get("boyut") or [1, 1])
    dets = [{"sinif": t["sinif"], "ad": kb["motifler"].get(t["sinif"], {}).get("adlar", {}).get("tr", t["sinif"]),
             "guven": t["guven"],
             "kutu": [round(t["bbox"][0] / W, 4), round(t["bbox"][1] / H, 4),
                      round(t["bbox"][2] / W, 4), round(t["bbox"][3] / H, 4)]} for t in motif.get("tespit", [])]
    base = f"/api/analiz/{aid}/dosya"
    return {"analiz_id": aid, "mod": persp.get("mod"), "boyut": [W, H],
            "duzeltilmis": f"{base}/02_duzeltilmis.png", "yeniden_png": f"{base}/09_yeniden.png",
            "yeniden_svg": f"{base}/09_yeniden.svg", "motifler_png": f"{base}/08_motifler.png",
            "palet": [{"hex": p["hex"], "oran": p["oran"]} for p in quant.get("palet", [])],
            "motifler": dets, "anlati": rd("anlati.json"), "uyari": UPLOAD_WARNING,
            "silinme_dk": TTL_SECONDS // 60}


@app.get("/api/analiz/{aid}/dosya/{name}")
def analiz_dosya(aid: str, name: str):
    if name not in ALLOWED_FILES:
        raise HTTPException(404, "Dosya yok.")
    path = _get(aid)["dir"] / "sonuc" / name
    if not path.exists():
        raise HTTPException(404, "Dosya henüz üretilmedi.")
    return FileResponse(path)


@app.delete("/api/analiz/{aid}")
def analiz_sil(aid: str):
    a = _analyses.pop(aid, None)
    if a:
        shutil.rmtree(a["dir"], ignore_errors=True)
    return {"silindi": bool(a)}


if WEB_DIR.exists():                                   # API'den sonra: web arayüzü
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
else:                                                  # yalnız API (Hugging Face Spaces): kısa tanıtım sayfası
    @app.get("/", response_class=HTMLResponse)
    def tanitim():
        muze = html.escape(os.environ.get("MUZE_ADRESI", ""), quote=True)
        link = f'<p>Müze: <a href="{muze}">{muze}</a></p>' if muze.startswith("https://") else ""
        return ('<!doctype html><meta charset="utf-8"><title>Motifin Dili API</title>'
                '<body style="font-family:system-ui;max-width:40em;margin:2em auto;padding:0 1em">'
                '<h1>Motifin Dili</h1><p>Bu sunucu, Anadolu kilimleri sanal müzesinin "kilimini yorumlat" '
                'API\'sidir. Yüklenen fotoğraflar yalnız analiz için işlenir ve en geç 15 dakikada silinir.</p>'
                f'{link}</body>')
