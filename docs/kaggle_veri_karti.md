# Motifin Dili: Anatolian Kilim Images

**Photographs of Anatolian kilims (flat-woven rugs) with corner, perspective and motif annotations.**
$n_real real photographs from Wikimedia Commons, $n_syn synthetic perspective images with exact homographies,
$n_scene synthetic multi-kilim scenes, $n_corner_f + $n_corner_o hand-checked corner annotations and $n_motif_box
motif bounding boxes in 13 traditional motif classes on $n_motif_img rectified kilims. Built for a classical image
processing course project: perspective correction, colour quantization and motif recognition.

Folder, column and label names are Turkish. Every one of them is explained in English below
(see the glossary). *Türkçe açıklama aşağıdadır.*

## Contents

| Part | Folder | Count |
|---|---|---|
| Real photo, frontal view (`frontal`) | `real/frontal/` | $n_frontal |
| Real photo, oblique view (`oblique`) | `real/oblique/` | $n_oblique |
| Real photo, only part of the kilim visible (`kismi` = partial) | `real/kismi/` | $n_kismi |
| Synthetic source: perspective-corrected kilim cropped to its border (`kaynak` = source) | `synthetic/kaynak/` | $n_kaynak |
| Synthetic, whole kilim visible (`tam` = full) | `synthetic/tam/` | $n_tam |
| Synthetic, one edge visible (`kismi_kenar` = partial edge) | `synthetic/kismi_kenar/` | $n_kismi_kenar |
| Synthetic, no edge visible, middle part only (`orta` = middle) | `synthetic/orta/` | $n_orta |
| Synthetic, background with kilim-like colours or patterns (`zor_arka_plan` = hard background) | `synthetic/zor_arka_plan/` | $n_zor |
| Synthetic multi-kilim scene, 2-3 kilims (`coklu` = multiple) | `synthetic/coklu/` | $n_scene scenes, $n_scene_kilim kilims |

$n_files images in total. The real photographs come from $n_groups distinct kilims (`kilim_grubu`).

## Suggested uses

- **Corner detection and perspective rectification:** the synthetic set has exact ground-truth corners and
  homographies, and real photos have hand-checked corners.
- **Motif detection or few-shot classification** on rectified kilims ($n_motif_box boxes, 13 classes, long-tailed).
- **Colour quantization and palette extraction** for textile images.
- **Multi-object localisation:** several kilims hanging side by side (`synthetic/coklu/`).
- Cultural heritage and digital humanities work on Anatolian textiles.

**Avoid leakage:** split train/test by `kilim_grubu`, never by image. Photographs of the same kilim share a
group, and every synthetic image inherits the group of its source kilim.

## Files and columns

Paths are relative to the dataset root. CSV files are UTF-8 with BOM.

### `metadata.csv` (real photographs)

| Column | Meaning |
|---|---|
| `id` | `commons_{pageid}`; a `_k{n}` suffix marks a kilim cropped from a multi-kilim photo |
| `dosya` (file) | Image path |
| `baslik`, `yazar`, `lisans`, `lisans_url`, `kaynak_url` | Commons title, author, licence, licence URL, source page |
| `erisim_tarihi` (access date) | Date the file was retrieved from Commons |
| `bolge` (region) | Origin given in the Commons description: a province or town, `Anadolu-genel` (general Anatolian) or `belirsiz` (unknown) |
| `tur` (type) | `frontal`, `oblique` or `kismi` (partial) |
| `cozunurluk` (resolution) | Width × height in pixels |
| `kilim_grubu` (kilim group) | Same code for different photos of the same kilim. Use it for grouped splits. |
| `not` (note) | Commons version (`varyant=thumb{width}` or `orijinal`), crop box, origin notes |

### `annotations/corners_frontal.csv`, `annotations/corners_oblique.csv`

The four kilim corners in image pixels, ordered top-left, top-right, bottom-right, bottom-left
(`x1,y1 … x4,y4`). Corners may lie outside the image when part of the kilim is out of frame.
`genislik`, `yukseklik` = image width and height.

- `durum` (status): `tamam` (done) or `tum_kare` (the kilim fills the whole frame).
- `oneri_hatasi_px` (suggestion error): largest distance between the automatic corner suggestion and the
  final mark. `0` means the suggestion was accepted as is. Report these rows separately when you evaluate
  corner detectors; otherwise results are biased towards the method that produced the suggestions.
- `tarih`: annotation date.

### `annotations/motifler.csv` (motifs)

$n_motif_box motif boxes on $n_motif_img kilims. Coordinates refer to the rectified image in `synthetic/kaynak/`
(`x, y, w, h` in pixels; `genislik`, `yukseklik` = image size).

- `sinif` (class): motif class, see the table.
- `kaynak` (origin of the box): `kullanici` = drawn by the project owner; `claude_oneri` = suggested by an AI
  assistant and checked and accepted one by one by the project owner; `kullanici_duzeltme` = suggested box whose
  class the project owner corrected.

| Class | Turkish name | English name | Boxes |
|---|---|---|---|
$motif_table_en

Motif names and meanings vary by region and weaver. This dataset labels shapes; it does not assign meanings.

### `synthetic/synthetic_index.csv`

One row per synthetic image.

- `kaynak_id`, `kaynak_dosya`: the rectified source kilim. `kilim_grubu`: its group. `kaynak_lisans`: its licence.
- `senaryo` (scenario): `tam`, `kismi_kenar`, `orta`, `zor_arka_plan` (see Contents).
  `zorluk` (difficulty): `kolay` (easy), `orta` (medium), `zor` (hard).
- `h11 … h33`: homography from the source image to the synthetic image (row-major).
- `x1,y1 … x4,y4`: kilim corners in the synthetic image (top-left, top-right, bottom-right, bottom-left);
  they may fall outside the image. They are the images of the source pixel corners `(0, 0)`, `(w-1, 0)`,
  `(w-1, h-1)`, `(0, h-1)` under the homography (`w`, `h` = `kaynak_genislik`, `kaynak_yukseklik`).
- `kose_gorunur` (corner visible): visibility of the four corners in the same order (`1111` = all visible).
- `gorunen_kenarlar` (visible edges): `ust` top, `sag` right, `alt` bottom, `sol` left.
- `arka_plan` (background): `duz` plain, `duvar` wall, `beton` concrete, `ahsap` wood, `ahsap_koyu` dark wood,
  `benzer_renk` kilim-like colour, `desenli` patterned.
- `sacak`: fringe added (1/0).
- `fotometrik` (photometric changes): `k` contrast, `p` brightness offset, `g` per-channel colour gain,
  `golge` shadow strength, `gurultu` noise, `bulaniklik` blur, `jpeg` JPEG quality.
- `seed`: per-image seed. The generator reproduces each image byte for byte from it.

### `synthetic/coklu_index.csv` (multi-kilim scenes)

One row per kilim in a scene: `sahne_id` (scene id), `kilim_sayisi` (kilims in scene), `kilim_no` (kilim number),
corners (`x1 … y4`), bounding box (`bbox_x, bbox_y, bbox_w, bbox_h`), `sacak` (fringe), `etiket_plakasi`
(a museum-style label plate was added).

### `CREDITS.csv`

Author, licence and source for every file. `degisiklik` (modification) states what was changed:
for example "değiştirilmedi" (unchanged) or "çok kilimli fotoğraftan tek kilim kırpıldı" (one kilim cropped from a
multi-kilim photo).

## Collection

- Images were collected from Wikimedia Commons categories and search terms through the API, with pauses
  between requests. Images whose description did not indicate Turkish/Anatolian origin, possible Caucasian or
  Persian pieces and images with a short side under 800 px were removed. Duplicates were removed with perceptual
  hashing (pHash/dHash).
- The final selection and the `frontal`/`oblique`/`kismi` split were made by hand.
- Synthetic images were generated only from Commons photos: corners were marked by hand, the kilim was
  rectified, placed on a procedural background with a random homography, and photometric distortion was added.
- Seller photos of unclear copyright were used only for internal measurements in the project. They are not
  in this dataset.

## Limitations

- `bolge` comes from Commons descriptions. Many images are `belirsiz` (unknown) or only `Anadolu-genel`.
  Not reliable for region classification.
- Few real oblique photos ($n_oblique).
- Motif labels cover $n_motif_img kilims and are not exhaustive: some motifs in the images are unlabelled, and some
  classes occur on a single kilim. Part of the labels started as AI suggestions and were then checked (`kaynak`).

## Licence and citation

The licence of each file is listed in `CREDITS.csv`.

- Real photographs keep their own licences: CC BY-SA 4.0 ($n_lic_bysa4), CC BY-SA 3.0 ($n_lic_bysa3),
  public domain ($n_lic_pd).
- Synthetic images and annotations are released under CC BY-SA 4.0. They are derived from Commons photos; the
  source author and the modification are listed in `CREDITS.csv`.

The cover image is a collage of eight rectified kilims from `synthetic/kaynak/` with their motif boxes
(CC BY-SA 4.0; photographers listed in `CREDITS.csv`).

Please credit the photographers using `CREDITS.csv`. To cite this dataset:
`Fatma Nur Karagöz, "Motifin Dili: Anatolian Kilim Images", Kaggle, 2026.`

## Project

- Getting started notebook: https://www.kaggle.com/code/fatmanurkaragz/motifin-dili-getting-started-with-kilims
- Source code (MIT): https://github.com/fatmanurkaragozz/Motifin-Dili
- Virtual kilim museum (21 of these kilims with their motifs and sourced interpretations, in Turkish):
  https://fatmanurkaragozz.github.io/Motifin-Dili/

---

## Türkçe açıklama

**Motifin Dili: Anadolu Kilimi Görselleri.** Wikimedia Commons'tan $n_real Anadolu kilimi fotoğrafı, bilinen
homografilerle üretilmiş $n_syn sentetik perspektif görüntüsü, $n_scene sentetik çoklu kilim sahnesi, $n_corner_f + $n_corner_o
elle kontrol edilmiş köşe işareti ve $n_motif_img düzleştirilmiş kilimde 13 geleneksel motif sınıfında $n_motif_box motif
kutusu. Eğitim/test ayrımını görsele göre değil `kilim_grubu` sütununa göre yapın.

### İçerik

| Bölüm | Klasör | Adet |
|---|---|---|
| Gerçek fotoğraf, karşıdan (`frontal`) | `real/frontal/` | $n_frontal |
| Gerçek fotoğraf, eğik açı (`oblique`) | `real/oblique/` | $n_oblique |
| Gerçek fotoğraf, kilimin yalnız bir bölümü görünüyor (`kismi`) | `real/kismi/` | $n_kismi |
| Sentetik kaynak: perspektifi düzeltilmiş, kilim sınırına kırpılmış kilim | `synthetic/kaynak/` | $n_kaynak |
| Sentetik, kilimin tamamı görünür (`tam`) | `synthetic/tam/` | $n_tam |
| Sentetik, bir kenar görünür (`kismi_kenar`) | `synthetic/kismi_kenar/` | $n_kismi_kenar |
| Sentetik, kenar görünmez, yalnız orta bölüm (`orta`) | `synthetic/orta/` | $n_orta |
| Sentetik, kilime benzer renkli ya da desenli zemin (`zor_arka_plan`) | `synthetic/zor_arka_plan/` | $n_zor |
| Sentetik çoklu sahne (2-3 kilim) | `synthetic/coklu/` | $n_scene sahne, $n_scene_kilim kilim |

Toplam $n_files görsel. Gerçek fotoğraflar $n_groups farklı kilim grubundan gelir.

### Dosyalar ve sütunlar

Tüm yollar paket köküne göredir. CSV dosyaları BOM'lu UTF-8'dir.

#### `metadata.csv` (gerçek fotoğraflar)

| Sütun | Anlamı |
|---|---|
| `id` | `commons_{pageid}`; çoklu fotoğraftan kırpılan kilimde `_k{n}` eki |
| `dosya` | Görselin yolu |
| `baslik`, `yazar`, `lisans`, `lisans_url`, `kaynak_url` | Wikimedia Commons dosya adı, yazar, lisans ve sayfa bağlantısı |
| `erisim_tarihi` | Commons'tan alındığı tarih |
| `bolge` | Kaynak açıklamasındaki köken: il/ilçe adı, `Anadolu-genel` ya da `belirsiz` |
| `tur` | `frontal` (karşıdan), `oblique` (eğik), `kismi` (bir bölümü görünür) |
| `cozunurluk` | Genişlik × yükseklik (piksel) |
| `kilim_grubu` | Aynı kilimin farklı fotoğrafları aynı kodu taşır. Eğitim/test ayrımında bu sütuna göre gruplayın. |
| `not` | Commons sürümü (`varyant=thumb{genişlik}` ya da `orijinal`), kırpma kutusu ve köken notları |

#### `annotations/corners_frontal.csv`, `annotations/corners_oblique.csv`

Kilimin dört köşesi, görselin piksel koordinatlarında. Sıra: sol üst, sağ üst, sağ alt, sol alt
(`x1,y1 … x4,y4`). Köşeler görselin dışında kalabilir (eğik fotoğrafta kilimin bir kısmı kadraj dışındaysa).

- `durum`: `tamam` ya da `tum_kare` (kilim görselin tamamını kaplıyor).
- `oneri_hatasi_px`: otomatik köşe önerisi ile son işaret arasındaki en büyük uzaklık. `0` ise öneri
  olduğu gibi kabul edilmiştir. Köşe bulma yöntemlerini ölçerken bu satırları ayrıca raporlamanız
  önerilir; aksi halde sonuç öneriyi üreten yönteme doğru yanlı olur.

#### `annotations/motifler.csv`

$n_motif_img kilimde $n_motif_box motif kutusu. Koordinatlar `synthetic/kaynak/` altındaki düzleştirilmiş
görsele göredir (`x, y, w, h` piksel; `genislik`, `yukseklik` görsel boyutu).

- `sinif`: motif sınıfı (aşağıdaki tablo).
- `kaynak`: kutunun kökeni. `claude_oneri` = yapay zekâ asistanının önerdiği, proje sahibinin tek tek
  kontrol edip kabul ettiği kutu; `kullanici` = proje sahibinin çizdiği kutu; `kullanici_duzeltme` = önerilen kutunun sınıfını proje sahibi
  değiştirmiştir.

| Sınıf | Kutu |
|---|---|
$motif_table

Sınıf adları: `elibelinde` (eli belinde), `kocboynuzu` (koçboynuzu), `kurt_agzi` (kurt ağzı),
`el_parmak_tarak` (el, parmak, tarak), `goz` (göz), `hac` (haç), `yildiz` (yıldız), `cengel` (çengel),
`muska` (muska), `su_yolu` (su yolu), `akrep` (akrep), `hayat_agaci` (hayat ağacı), `kupe` (küpe),
`diger` (diğer).

#### `synthetic/synthetic_index.csv`

Her satır bir sentetik görsel.

- `kaynak_id`, `kaynak_dosya`: üretildiği düzleştirilmiş kilim.
- `senaryo`: `tam`, `kismi_kenar`, `orta`, `zor_arka_plan`. `zorluk`: `kolay`, `orta`, `zor`.
- `h11 … h33`: kaynak görselden sentetik görsele homografi matrisi (satır sırasıyla).
- `x1,y1 … x4,y4`: kilim köşelerinin sentetik görseldeki yeri (sol üst, sağ üst, sağ alt, sol alt).
  Görüntü dışına düşebilir. Kaynak görselin `(0, 0)`, `(w-1, 0)`, `(w-1, h-1)`, `(0, h-1)` piksel köşelerinin
  homografiyle izdüşümüdür (`w`, `h` = `kaynak_genislik`, `kaynak_yukseklik`).
- `kose_gorunur`: dört köşenin görünürlüğü, aynı sırayla (`1111` = hepsi görünür).
- `gorunen_kenarlar`: görünen kenarlar (`ust;sag;alt;sol`).
- `arka_plan`, `sacak` (saçak eklendi mi), `fotometrik` (parlaklık, gölge, gürültü, bulanıklık, JPEG kalitesi).
- `seed`: görsel başına tohum. Üretim kodu aynı tohumla aynı görseli bayt bayt yeniden üretir.

#### `synthetic/coklu_index.csv`

Her satır bir sahnedeki bir kilim: `sahne_id`, `kilim_no`, köşeler (`x1 … y4`), çevreleyen kutu
(`bbox_x, bbox_y, bbox_w, bbox_h`), `sacak`, `etiket_plakasi` (müze etiketine benzer bir plaka eklendi mi).

### Nasıl toplandı

- Görseller Wikimedia Commons kategorilerinden ve terim aramalarından API ile toplandı. İstekler
  arasında bekleme kondu. Türk/Anadolu kökeni açıklamada geçmeyen, Kafkas/İran kökenli olabilecek ya da
  kısa kenarı 800 pikselden küçük görseller elendi. Algısal özetle (pHash/dHash) kopyalar ayıklandı.
- Son seçimi ve `frontal`/`oblique`/`kismi` ayrımını proje sahibi elle yaptı.
- Sentetik görseller yalnızca Commons fotoğraflarından üretildi: kilimin köşeleri elle işaretlendi,
  perspektifi düzeltildi, rastgele bir homografi ile prosedürel bir zemine yerleştirildi, ardından
  fotometrik bozulma eklendi.
- Telif durumu belirsiz satıcı fotoğrafları projede yalnız iç ölçümlerde kullanıldı. Bu pakette yer almaz.

### Sınırlamalar

- `bolge` bilgisi Commons açıklamalarından gelir. Birçok görselde köken `belirsiz` ya da yalnız
  `Anadolu-genel`dir. Bölge sınıflandırması için güvenilir değildir.
- Gerçek eğik fotoğraf sayısı azdır ($n_oblique).
- Motif etiketleri $n_motif_img kilimle sınırlıdır ve eksiksiz değildir: görsellerde etiketlenmemiş motifler
  vardır. Bazı sınıflar tek kilimde geçer. Etiketlerin bir bölümü yapay zekâ önerisi olarak başlayıp
  kontrol edilmiştir (`kaynak` sütunu).
- Motif adları ve yorumları bölgeye ve dokuyana göre değişir. Bu paket motiflerin anlamını vermez.

### Lisans ve atıf

Her dosyanın lisansı `CREDITS.csv` dosyasında ayrı ayrı yazılıdır.

- Gerçek fotoğraflar kendi lisanslarıyla dağıtılır: CC BY-SA 4.0 ($n_lic_bysa4), CC BY-SA 3.0
  ($n_lic_bysa3), kamu malı ($n_lic_pd).
- Sentetik görseller ve ek açıklamalar CC BY-SA 4.0 ile dağıtılır. Bunlar Commons fotoğraflarından
  türetilmiştir; kaynak görselin yazarı ve yapılan değişiklik `CREDITS.csv`'dedir.

Kapak görseli, `synthetic/kaynak/` klasöründeki sekiz düzleştirilmiş kilimin motif kutularıyla birlikte
kolajıdır (CC BY-SA 4.0; fotoğrafçılar `CREDITS.csv`'de).

Kullanırken lütfen görsellerin yazarlarına `CREDITS.csv`'deki bilgilerle atıf yapın.

Bu veri setini şöyle anabilirsiniz: `Fatma Nur Karagöz, "Motifin Dili: Anadolu Kilimi Görselleri", 2026.`

### Proje

- Başlangıç not defteri (İngilizce): https://www.kaggle.com/code/fatmanurkaragz/motifin-dili-getting-started-with-kilims
- Kaynak kod (MIT lisansı): https://github.com/fatmanurkaragozz/Motifin-Dili
- Sanal kilim müzesi (bu kilimlerin 21'i, motifleri ve kaynaklı yorumlarıyla): https://fatmanurkaragozz.github.io/Motifin-Dili/
