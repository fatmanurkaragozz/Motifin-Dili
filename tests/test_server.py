"""Web sunucusu testleri (K-025). Çalıştırma: python -m tests.test_server

Müze verisi (web/data/kilims.json) ve motif modeli (outputs/model/motif_knn.joblib) gerekir.
"""
from __future__ import annotations

import io
import time

import cv2
import numpy as np
from fastapi.testclient import TestClient

from server import app as srv
from src.config import SYNTHETIC_DIR
from src.io_utils import read_csv_rows

SAMPLE = SYNTHETIC_DIR / "tam" / sorted(p.name for p in (SYNTHETIC_DIR / "tam").glob("*.jpg"))[0]


def _jpeg(path=SAMPLE) -> bytes:
    ok, buf = cv2.imencode(".jpg", cv2.imread(str(path)))
    assert ok
    return buf.tobytes()


def _upload(c, data: bytes, ctype="image/jpeg"):
    return c.post("/api/analiz", files={"gorsel": ("k.jpg", io.BytesIO(data), ctype)})


def test_museum_has_attribution_and_no_seller_images(c):
    r = c.get("/api/kilimler")
    assert r.status_code == 200
    ks = r.json()["kilimler"]
    assert ks and all(k["id"].startswith("commons_") for k in ks)
    for k in ks:
        assert k["atif"]["yazar"] and k["atif"]["lisans"] and k["atif"]["kaynak_url"].startswith("https://commons.wikimedia.org/")
        assert k["anlati"]["ozet"]
    assert c.get(f"/api/kilimler/{ks[0]['id']}").status_code == 200
    assert c.get("/api/kilimler/yok").status_code == 404


def test_full_flow_and_cleanup(c):
    r = _upload(c, _jpeg())
    assert r.status_code == 200, r.text
    a = r.json()
    assert len(a["koseler"]) == 4 and a["genislik"] > 0
    aid = a["analiz_id"]
    assert c.get(a["gorsel"]).status_code == 200
    t = c.post(f"/api/analiz/{aid}/tamamla", json={"koseler": a["koseler"], "dondur": False})
    assert t.status_code == 200, t.text
    res = t.json()
    assert res["mod"] == "A" and res["anlati"]["ozet"] and isinstance(res["motifler"], list)
    for m in res["motifler"]:
        assert all(0 <= v <= 1.0001 for v in m["kutu"])
    assert c.get(res["duzeltilmis"]).status_code == 200
    assert c.get(res["yeniden_svg"]).status_code == 200
    assert c.get(f"/api/analiz/{aid}/dosya/girdi.png").status_code == 404        # izinli ad değil
    assert c.get(f"/api/analiz/{aid}/dosya/..%2F..%2Fetc%2Fpasswd").status_code == 404
    d = srv._analyses[aid]["dir"]
    assert d.exists()
    assert c.delete(f"/api/analiz/{aid}").json()["silindi"] is True
    assert not d.exists()
    assert c.post(f"/api/analiz/{aid}/tamamla", json={"dondur": True}).status_code == 404


def test_rotate_mode(c):
    aid = _upload(c, _jpeg()).json()["analiz_id"]
    t = c.post(f"/api/analiz/{aid}/tamamla", json={"dondur": True})
    assert t.status_code == 200 and t.json()["mod"] == "C"
    c.delete(f"/api/analiz/{aid}")


def test_ttl_expiry_removes_files(c):
    aid = _upload(c, _jpeg()).json()["analiz_id"]
    d = srv._analyses[aid]["dir"]
    srv._cleanup(now=time.time() + srv.TTL_SECONDS + 1)
    assert aid not in srv._analyses and not d.exists()


def test_rejects_bad_uploads(c):
    assert _upload(c, b"merhaba", "text/plain").status_code == 415
    assert _upload(c, b"bu bir gorsel degil", "image/jpeg").status_code == 415
    assert _upload(c, b"\xff" * (srv.MAX_BYTES + 10)).status_code == 413
    aid = _upload(c, _jpeg()).json()["analiz_id"]
    bad = c.post(f"/api/analiz/{aid}/tamamla", json={"koseler": [[0, 0], [1, 1]]})
    assert bad.status_code == 422
    far = c.post(f"/api/analiz/{aid}/tamamla", json={"koseler": [[-1e6, 0], [10, 0], [10, 10], [0, 10]]})
    assert far.status_code == 422
    c.delete(f"/api/analiz/{aid}")


def test_health_and_capacity_limit(c):
    assert c.get("/api/saglik").json()["durum"] == "hazir"
    old = srv.AZAMI_ANALIZ
    try:
        srv.AZAMI_ANALIZ = 1
        aid = _upload(c, _jpeg()).json()["analiz_id"]
        assert _upload(c, _jpeg()).status_code == 503              # dolu: yeni analiz kabul edilmez
        c.delete(f"/api/analiz/{aid}")
        r = _upload(c, _jpeg())                                    # yer açılınca yeniden kabul edilir
        assert r.status_code == 200
        c.delete(f"/api/analiz/{r.json()['analiz_id']}")
    finally:
        srv.AZAMI_ANALIZ = old


def test_cors_same_origin_by_default(c):
    r = c.get("/api/saglik", headers={"Origin": "https://baska.example"})
    assert "access-control-allow-origin" not in r.headers


CORS_CHECK = """
from fastapi.testclient import TestClient
from server import app as srv
c = TestClient(srv.app)                      # yaşam döngüsü çalışmaz: geçici klasöre dokunulmaz
ok = "https://ornek.github.io"
r = c.get("/api/saglik", headers={"Origin": ok})
assert r.headers.get("access-control-allow-origin") == ok, r.headers
r = c.get("/api/saglik", headers={"Origin": "https://kotu.example"})
assert "access-control-allow-origin" not in r.headers
pre = {"Origin": ok, "Access-Control-Request-Method": "DELETE"}
assert c.options("/api/analiz/x", headers=pre).status_code == 200
pre["Origin"] = "https://kotu.example"
assert c.options("/api/analiz/x", headers=pre).status_code == 400
print("cors tamam")
"""


def test_cors_only_listed_origins(c):
    import os
    import subprocess
    import sys
    env = dict(os.environ, IZINLI_KOKENLER="https://ornek.github.io/")
    r = subprocess.run([sys.executable, "-c", CORS_CHECK], env=env, capture_output=True, text=True,
                       cwd=srv.ROOT, timeout=120)
    assert r.returncode == 0 and "cors tamam" in r.stdout, r.stderr[-2000:]


def test_static_site_served(c):
    r = c.get("/")
    assert r.status_code == 200 and "Motifin Dili" in r.text


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    with TestClient(srv.app) as c:
        for t in tests:
            t(c)
            print("geçti ", t.__name__)
    assert not srv._analyses, "kapanışta geçici analiz kalmamalı"
    print(f"{len(tests)}/{len(tests)} test geçti")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
