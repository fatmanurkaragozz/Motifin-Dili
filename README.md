# Motifin Dili

[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-green.svg)](LICENSE)
[![Canlı müze](https://img.shields.io/badge/canl%C4%B1-sanal%20m%C3%BCze-a3361f.svg)](https://fatmanurkaragozz.github.io/Motifin-Dili/)
[![Kaggle veri seti](https://img.shields.io/badge/Kaggle-veri%20seti-20beff.svg)](https://www.kaggle.com/datasets/fatmanurkaragz/motifin-dili-anatolian-kilims)

Görüntü işleme ile Anadolu kilimlerinin okunması ve dijital olarak yeniden oluşturulması
(YMH463 Görüntü İşleme dönem projesi).

İnternetten toplanan kilim fotoğraflarına klasik görüntü işleme yöntemleri uygulanır. İşlem hattında derin öğrenme
kullanılmaz; hazır eğitilmiş bir ağ (DINOv2) yalnız karşılaştırma için denenmiştir.

```
fotoğraf → sahne ayrıştırma (çoklu kilim) → perspektif düzeltme → Gauss alçak geçiren süzgeç (FFT)
        → renk kuantalama (Lab K-means) → morfolojik temizlik → motif tanıma (k-NN)
        → bilgi tabanı ("bilinen yorumlar" + kaynak) → dijital yeniden oluşturma (PNG + SVG)
```

Sonuçlar: [docs/sonuclar.md](docs/sonuclar.md) · Yöntem kararları: [docs/kararlar.md](docs/kararlar.md)

Uygulama: web ve mobilde gezilebilen **sanal kilim müzesi** + kendi fotoğrafını yorumlatma (yalnız yerel sürümde; bkz. aşağıda).
Canlı müze: <https://fatmanurkaragozz.github.io/Motifin-Dili/> (telefon ve bilgisayar için aynı adres).
Veri seti (Commons görselleri, sentetik set, köşe ve motif etiketleri, CC BY-SA 4.0):
[Kaggle](https://www.kaggle.com/datasets/fatmanurkaragz/motifin-dili-anatolian-kilims) ·
[başlangıç not defteri](https://www.kaggle.com/code/fatmanurkaragz/motifin-dili-getting-started-with-kilims).

## Kurulum

Python 3.11+ gerekir (geliştirme 3.14 ile yapıldı).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Hızlı kullanım: tek fotoğraf

```bash
python run_pipeline.py --image kilim_dataset/oblique/commons_145591822.jpg --id deneme
```

Çıktılar `outputs/deneme/` altına yazılır. Fotoğrafta birden fazla kilim bulunursa her kilim
`outputs/deneme/k1/`, `k2/` … klasörüne ayrı ayrı işlenir.

| Dosya | İçerik |
|---|---|
| `00_sahne.png` | Bulunan kilimler (yalnız çoklu sahnede, klasörün kökünde) |
| `01_kose.png` | Bulunan köşeler (tek kilimli fotoğrafta) |
| `02_duzeltilmis.png` | Perspektifi düzeltilmiş kilim |
| `03_spektrum.png`, `04_filtreli.png` | Genlik spektrumu ve süzülmüş görüntü |
| `05_kuantalanmis.png`, `05_palet.png`, `06_k_secimi.png` | Renk kuantalama, palet, K tanı grafiği |
| `07_bilesenler.png` | Morfolojik temizlik sonrası renk bölgeleri |
| `08_motifler.png`, `motifler.json` | Tanınan motifler (kutu, sınıf, güven) |
| `bilgi.md` | Tanınan motifler için kaynaklı "bilinen yorumlar" |
| `09_yeniden.png`, `09_yeniden.svg` | Dijital yeniden çizim |
| `*.json` | Her aşamanın sayısal sonuçları (mod, K, bileşen sayısı …) |

Seçenekler:

| Seçenek | Anlamı |
|---|---|
| `--manual-corners` | Köşeleri fareyle seç (sürükle, büyüteç, ENTER onay) |
| `--interactive` | Otomatik köşe bulunamazsa döndürme (Mod C) yerine elle seçim penceresi aç |
| `--single` | Sahne ayrıştırmayı atla, fotoğrafı tek kilim say |
| `--k 8` | Renk sayısını sabitle (varsayılan `auto`) |
| `--steps perspektif,frekans,kuantalama` | Yalnız bu aşamaları çalıştır |

Perspektif modları: **A** dört köşe bulundu, homografi uygulandı. **C** köşe bulunamadı (kısmi
fotoğraf): dokuma yönüne göre döndürüldü. Kullanılan mod `perspektif.json` içinde yazar.

## Sanal kilim müzesi (web + mobil)

```bash
python scripts/export_museum.py                        # müze verisi: web/data/ (görseller git dışında)
uvicorn server.app:app --host 127.0.0.1 --port 8000    # yalnız bu bilgisayar: http://127.0.0.1:8000
uvicorn server.app:app --host 0.0.0.0 --port 8000      # telefon için (aynı Wi-Fi): http://<bilgisayar-IP>:8000
```

- 3D salonda 21 Commons kilimi (elle kontrol edilmiş motif etiketleriyle). Sürükle: bak · dokun/tıkla: kilime
  git · WASD/oklar: yürü. Kilime yaklaşınca panel açılır: fotoğraf, motifler, dijital çizim, palet, kaynaklı
  "Bu kilimde anlatılanlar" ve CC BY-SA atfı. `#k=<kilim_id>` doğrudan bir kilimi açar.
- "Kilimini yorumlat": fotoğraf yükle ya da çek → köşeleri düzelt → işlem hattı sonucu. Giriş yok; yüklenen
  görsel en geç 15 dakikada silinir; en çok 10 MB / 50 MP.
- Anlatı yalnız bilgi tabanındaki kaynaklı yorumlardan kurulur (`src/narrative.py`); dil modeli kullanılmaz.
- Sunucu `0.0.0.0` ile açıldığında aynı ağdaki herkes erişebilir; sunumdan sonra kapatın.

### Yayın: GitHub Pages (K-027)

Müze statik bir site olarak GitHub Pages'te yayınlanır. "Kilimini yorumlat" bir Python sunucusu gerektirdiği için
yalnız yerel sürümde vardır; yayındaki sitede bu düğme görünmez.

```bash
# web/ + görseller → outputs/site/; --yayinla ile tek commit'lik gh-pages dalına itilir
python scripts/build_site.py --yayinla
```

- GitHub'da Settings → Pages → Branch: `gh-pages` / `(root)`. Görseller ana dala girmez (K-001), yalnız
  `gh-pages` dalında durur.
- Site, API adresini `web/js/ayar.js`'den okur: `''` yerel sunucu, `null` sunucusuz yayın, `'https://…'`
  ayrı sunucu.
- Ayrı sunucu için hazır paket: `python scripts/build_hf_space.py` → `outputs/hf_space/` (Docker, torch'suz;
  CORS yalnız `github.io` kökenine açık, en çok 20 analiz, erişim günlüğü kapalı). Hugging Face Docker
  Space'leri Aralık 2026 itibarıyla PRO abonelik istediği için şimdilik kullanılmıyor. Bir sunucu bulunursa
  `build_site.py --api https://…` ile site yeniden yayınlanır.

## Veri seti

Görseller git'e alınmaz (telif ve boyut; bkz. `docs/kararlar.md` K-001). Yayımlanabilir kısmı (128 Commons
fotoğrafı, sentetik set ve etiketler; satıcı görselleri hariç) Kaggle'dadır:
[fatmanurkaragz/motifin-dili-anatolian-kilims](https://www.kaggle.com/datasets/fatmanurkaragz/motifin-dili-anatolian-kilims).
Kayıtlar repoda izlenir:

| Dosya | İçerik |
|---|---|
| `kilim_dataset/metadata.csv` | 148 görsel: kaynak, lisans, tür (`frontal`/`oblique`/`kismi`), bölge, `kilim_grubu` |
| `kilim_dataset/candidates/` | Commons aday listeleri, eleme ve seçim kayıtları |
| `kilim_dataset/annotations/corners_*.csv` | Elle doğrulanmış kilim köşeleri |
| `kilim_dataset/annotations/motifler.csv` | Motif kutuları (21 kilim, 503 kutu, 13 sınıf) |
| `kilim_dataset/synthetic/*_index.csv` | Sentetik görsellerin homografisi, köşeleri, tohumu |
| `data/bilgi_tabani.json` | 21 motif, 62 kaynaklı yorum (16 doğrudan, 46 ikincil atıf), 7 tema |

128 görsel Wikimedia Commons'tan (CC BY-SA 4.0 / 3.0, kamu malı), 20 görsel satıcı sitesinden alınan
ekran görüntüsüdür. Satıcı görsellerinin lisansı belirsizdir: yalnız iç ölçümde kullanılır, sentetik veriye
kaynak olmaz ve yayımlanmaz.

## Baştan yeniden üretme

Adımlar sırayla. İndirme ve elle işaretleme adımları zaman alır; köşe ve motif kayıtları repoda olduğu
için çoğu adım atlanabilir.

```bash
# 1) Veri: aday listesi (indirmez) → onaylı indirme → eleme → elle seçim
python scripts/collect_commons.py
python scripts/download_candidates.py            # istekler arası bekleme, User-Agent; üzerine yazmaz
python scripts/filter_dedup.py                   # kısa kenar ≥ 800 px, pHash/dHash kopya eleme
python scripts/apply_selection.py --selection <secim_commons.csv>
python scripts/crop_multi.py --selection <secim_commons.csv>   # çoklu kilim fotoğraflarını kırp
python scripts/add_manual.py --apply             # raw/ altına elle konan görseller

# 2) Elle doğruluk: köşeler (repoda hazır)
python scripts/mark_corners.py                   # frontal
python scripts/mark_corners.py --tur oblique

# 3) Sentetik veri (tohumla bayt bayt aynı çıkar)
python scripts/make_synthetic.py

# 4) Ölçümler → outputs/eval/
python scripts/eval_perspective.py
python scripts/plot_perspective.py --methods yok,duz_kenar_kontrast
python scripts/eval_quantize.py
python scripts/eval_morphology.py

# 5) Motif tanıma: etiketleme (repoda hazır) → eğitim + gruplanmış CV → outputs/model/
python scripts/label_motifs.py
python scripts/train_motifs.py                                   # işlem hattının modeli (klasik)
python scripts/download_templates.py                             # Commons motif çizimleri (onaylı indirme)
python scripts/train_motifs.py --oznitelik klasik,dinov2,birlesik [--cogaltma] [--sablon]   # karşılaştırma

# 6) Toplu koşu ve paneller
OMP_NUM_THREADS=3 nice -n 15 python scripts/batch_run.py     # outputs/toplu_ozet.csv
python scripts/make_panels.py kilim_dataset/oblique/commons_145591822.jpg:uu_145591822

# 7) Kaggle paketi → outputs/kaggle/ (yükleme ayrı ve elle onaylı; kaggle auth login gerekir)
python scripts/export_kaggle.py --kullanici <kaggle-kullanici>
kaggle datasets create -p outputs/kaggle/<paket> -r zip          # ilk yükleme (gizli)

# 8) Sanal müze verisi ve rapor şekilleri
python scripts/export_museum.py
python scripts/report_figures.py
```

DINOv2 karşılaştırması `torch`/`timm` ile ilk çalıştırmada model ağırlıklarını Hugging Face'ten indirir (~88 MB);
işlem hattının varsayılanı klasik özniteliklerdir ve bunlara ihtiyaç duymaz.

Uzun ölçümler makineyi ısıtabilir; `OMP_NUM_THREADS=3 nice -n 15` ile çekirdek sayısını sınırlayın.

## Testler

```bash
python -m tests.test_frequency_quantize
python -m tests.test_morphology_reconstruct
python -m tests.test_narrative
python -m tests.test_server
python -m tests.test_deep_features      # torch + timm gerekir
```

## Klasör yapısı

| Klasör | İçerik |
|---|---|
| `src/` | Aşama modülleri: `scene`, `perspective`, `corner_ui`, `frequency`, `quantize`, `morphology`, `motifs`, `knowledge`, `narrative`, `reconstruct`, `synthetic`, `deep_features` (karşılaştırma) |
| `server/` | Sanal müze ve yükleme API'si (FastAPI) |
| `deploy/hf_space/` | Hugging Face Spaces şablonları (Dockerfile, requirements, README) |
| `web/` | Müze arayüzü (HTML/CSS/JS, Three.js yerel kopya); `web/data/kilims.json` |
| `scripts/` | Veri toplama, etiketleme, sentetik veri, ölçüm, toplu koşu ve dışa aktarım |
| `kilim_dataset/` | `raw/` (orijinaller, değiştirilmez), `frontal/`, `oblique/`, `kismi/`, `crops/`, `synthetic/`, `annotations/`, `candidates/`, `sablonlar/` |
| `data/` | `bilgi_tabani.json` |
| `docs/` | `kararlar.md`, `sonuclar.md`, `kaggle_veri_karti.md` |
| `outputs/` | Aşama çıktıları, `eval/` ölçümleri, `model/`, `toplu/` (git'e alınmaz) |
| `tests/` | Birim testleri |

## Motif yorumları hakkında

Sistem bir motife kesin anlam vermez. Tanınan motif için bilgi tabanındaki **bilinen yorumları**
kaynağıyla gösterir. Yorumlar bölgeye ve dokuyana göre değişir. Kaynağı bu projede doğrudan okunmayan
yorumlar "ikincil atıf" olarak işaretlidir.

## Lisans

- Kod: [MIT Lisansı](LICENSE). Kodu kullanabilir, değiştirebilir ve dağıtabilirsiniz; telif ve lisans notunun
  korunması yeterlidir.
- Kilim fotoğrafları Wikimedia Commons'tandır ve kendi lisanslarıyla (çoğunlukla CC BY-SA) kullanılır.
  Müzedeki düzeltilmiş görseller ve dijital çizimler bu fotoğraflardan türetilmiştir; aynı lisansla
  paylaşılır. Yazar ve lisans her kilimin panelinde yazar.
- Bilgi tabanındaki motif yorumları belirtilen kaynaklardan alıntıdır; o kaynakların haklarına tabidir.
- Site simgesi (`web/favicon*`, `web/icon-192.png`, `web/apple-touch-icon.png`), Sivrihisar kilimindeki "eli belinde"
  motifinden kırpılmıştır: Dosseman, "Ankara Displays in Ankara Vakıf Eserleri Müzesi Kilim from Sivrihisar in
  2014 16.jpg", Wikimedia Commons, CC BY-SA 4.0. Bağlantı önizleme görseli (`web/og-onizleme.jpg`) müzenin
  ekran görüntüsüdür; arka plandaki kilimlerin atfı panellerde yazar.
- Three.js (`web/vendor/`) MIT lisanslıdır.
