# Motifin Dili

Görüntü işleme ile Anadolu kilimlerinin okunması ve dijital olarak yeniden oluşturulması
(YMH463 Görüntü İşleme dönem projesi).

İnternetten toplanan kilim görsellerine klasik yöntemlerle şu adımlar uygulanır:
perspektif düzeltme → frekans analizi → renk kuantalama → morfolojik işlemler → motif tanıma →
bilgi tabanı eşleştirme → dijital yeniden oluşturma.

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Klasör yapısı

| Klasör | İçerik |
|---|---|
| `src/` | Aşama modülleri (`perspective`, `frequency`, `quantize`, `morphology`, `motifs`, `knowledge`, `reconstruct`) |
| `scripts/` | Veri toplama, eleme, sentetik veri ve değerlendirme script'leri |
| `kilim_dataset/` | `raw/` (orijinaller), `frontal/`, `oblique/`, `synthetic/`, `candidates/`, `metadata.csv` |
| `data/` | `bilgi_tabani.json` (motif yorumları ve kaynakları) |
| `docs/` | `kararlar.md` (yöntem kararları ve gerekçeleri) |
| `outputs/` | Her görselin aşama çıktıları (`outputs/<gorsel_id>/`) |
| `notebooks/` | Denemeler |

Görseller git'e alınmaz (bkz. `docs/kararlar.md`, K-001).

## Kullanım

```bash
# Wikimedia Commons'tan aday listesi (indirme yapmaz)
python scripts/collect_commons.py

# İşlem hattı (aşamalar tamamlandıkça)
python run_pipeline.py --image <gorsel_yolu> --id <gorsel_id>
```
