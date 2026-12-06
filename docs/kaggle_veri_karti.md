# Motifin Dili: Anadolu Kilimi Görselleri

**English summary.** $n_real photographs of Anatolian kilims (flat-woven rugs) from Wikimedia Commons,
grouped by viewpoint (frontal $n_frontal, oblique $n_oblique, partial $n_kismi). The dataset also contains
$n_syn synthetic perspective images with known homographies, $n_scene synthetic multi-kilim scenes,
$n_corner_f + $n_corner_o hand-checked corner annotations, and $n_motif_box motif bounding boxes
(13 traditional motif classes) on $n_motif_img rectified kilims. It was built for a classical image
processing course project (perspective correction, colour quantization, motif recognition).
Column names and labels are in Turkish; a glossary is given below. Every image keeps its own
licence; see `CREDITS.csv`.

---

## İçerik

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

## Dosyalar ve sütunlar

Tüm yollar paket köküne göredir. CSV dosyaları BOM'lu UTF-8'dir.

### `metadata.csv` (gerçek fotoğraflar)

| Sütun | Anlamı |
|---|---|
| `id` | `commons_<pageid>`; çoklu fotoğraftan kırpılan kilimde `_k<n>` eki |
| `dosya` | Görselin yolu |
| `baslik`, `yazar`, `lisans`, `lisans_url`, `kaynak_url` | Wikimedia Commons dosya adı, yazar, lisans ve sayfa bağlantısı |
| `erisim_tarihi` | Commons'tan alındığı tarih |
| `bolge` | Kaynak açıklamasındaki köken: il/ilçe adı, `Anadolu-genel` ya da `belirsiz` |
| `tur` | `frontal` (karşıdan), `oblique` (eğik), `kismi` (bir bölümü görünür) |
| `cozunurluk` | Genişlik × yükseklik (piksel) |
| `kilim_grubu` | Aynı kilimin farklı fotoğrafları aynı kodu taşır. Eğitim/test ayrımında bu sütuna göre gruplayın. |
| `not` | Commons sürümü (`varyant=thumb<genişlik>` ya da `orijinal`), kırpma kutusu ve köken notları |

### `annotations/corners_frontal.csv`, `annotations/corners_oblique.csv`

Kilimin dört köşesi, görselin piksel koordinatlarında. Sıra: sol üst, sağ üst, sağ alt, sol alt
(`x1,y1 … x4,y4`). Köşeler görselin dışında kalabilir (eğik fotoğrafta kilimin bir kısmı kadraj dışındaysa).

- `durum`: `tamam` ya da `tum_kare` (kilim görselin tamamını kaplıyor).
- `oneri_hatasi_px`: otomatik köşe önerisi ile son işaret arasındaki en büyük uzaklık. `0` ise öneri
  olduğu gibi kabul edilmiştir. Köşe bulma yöntemlerini ölçerken bu satırları ayrıca raporlamanız
  önerilir; aksi halde sonuç öneriyi üreten yönteme doğru yanlı olur.

### `annotations/motifler.csv`

$n_motif_img kilimde $n_motif_box motif kutusu. Koordinatlar `synthetic/kaynak/` altındaki düzleştirilmiş
görsele göredir (`x, y, w, h` piksel; `genislik`, `yukseklik` görsel boyutu).

- `sinif`: motif sınıfı (aşağıdaki tablo).
- `kaynak`: kutunun kökeni. `claude_oneri` = yapay zekâ asistanının önerdiği, proje sahibinin tek tek
  kontrol edip kabul ettiği kutu; `kullanici` = proje sahibinin çizdiği kutu.

| Sınıf | Kutu |
|---|---|
$motif_table

Sınıf adları: `elibelinde` (eli belinde), `kocboynuzu` (koçboynuzu), `kurt_agzi` (kurt ağzı),
`el_parmak_tarak` (el, parmak, tarak), `goz` (göz), `hac` (haç), `yildiz` (yıldız), `cengel` (çengel),
`muska` (muska), `su_yolu` (su yolu), `akrep` (akrep), `hayat_agaci` (hayat ağacı), `kupe` (küpe),
`diger` (diğer).

### `synthetic/synthetic_index.csv`

Her satır bir sentetik görsel.

- `kaynak_id`, `kaynak_dosya`: üretildiği düzleştirilmiş kilim.
- `senaryo`: `tam`, `kismi_kenar`, `orta`, `zor_arka_plan`. `zorluk`: `kolay`, `orta`, `zor`.
- `h11 … h33`: kaynak görselden sentetik görsele homografi matrisi (satır sırasıyla).
- `x1,y1 … x4,y4`: kilim köşelerinin sentetik görseldeki yeri (sol üst, sağ üst, sağ alt, sol alt).
  Görüntü dışına düşebilir.
- `kose_gorunur`: dört köşenin görünürlüğü, aynı sırayla (`1111` = hepsi görünür).
- `gorunen_kenarlar`: görünen kenarlar (`ust;sag;alt;sol`).
- `arka_plan`, `sacak` (saçak eklendi mi), `fotometrik` (parlaklık, gölge, gürültü, bulanıklık, JPEG kalitesi).
- `seed`: görsel başına tohum. Üretim kodu aynı tohumla aynı görseli bayt bayt yeniden üretir.

### `synthetic/coklu_index.csv`

Her satır bir sahnedeki bir kilim: `sahne_id`, `kilim_no`, köşeler (`x1 … y4`), çevreleyen kutu
(`bbox_x, bbox_y, bbox_w, bbox_h`), `sacak`, `etiket_plakasi` (müze etiketine benzer bir plaka eklendi mi).

## Nasıl toplandı

- Görseller Wikimedia Commons kategorilerinden ve terim aramalarından API ile toplandı. İstekler
  arasında bekleme kondu. Türk/Anadolu kökeni açıklamada geçmeyen, Kafkas/İran kökenli olabilecek ya da
  kısa kenarı 800 pikselden küçük görseller elendi. Algısal özetle (pHash/dHash) kopyalar ayıklandı.
- Son seçimi ve `frontal`/`oblique`/`kismi` ayrımını proje sahibi elle yaptı.
- Sentetik görseller yalnızca Commons fotoğraflarından üretildi: kilimin köşeleri elle işaretlendi,
  perspektifi düzeltildi, rastgele bir homografi ile prosedürel bir zemine yerleştirildi, ardından
  fotometrik bozulma eklendi.
- Telif durumu belirsiz satıcı fotoğrafları projede yalnız iç ölçümlerde kullanıldı. Bu pakette yer almaz.

## Sınırlamalar

- `bolge` bilgisi Commons açıklamalarından gelir. Birçok görselde köken `belirsiz` ya da yalnız
  `Anadolu-genel`dir. Bölge sınıflandırması için güvenilir değildir.
- Gerçek eğik fotoğraf sayısı azdır ($n_oblique).
- Motif etiketleri $n_motif_img kilimle sınırlıdır ve eksiksiz değildir: görsellerde etiketlenmemiş motifler
  vardır. Bazı sınıflar tek kilimde geçer. Etiketlerin bir bölümü yapay zekâ önerisi olarak başlayıp
  kontrol edilmiştir (`kaynak` sütunu).
- Motif adları ve yorumları bölgeye ve dokuyana göre değişir. Bu paket motiflerin anlamını vermez.

## Lisans ve atıf

Her dosyanın lisansı `CREDITS.csv` dosyasında ayrı ayrı yazılıdır.

- Gerçek fotoğraflar kendi lisanslarıyla dağıtılır: CC BY-SA 4.0 ($n_lic_bysa4), CC BY-SA 3.0
  ($n_lic_bysa3), kamu malı ($n_lic_pd).
- Sentetik görseller ve ek açıklamalar CC BY-SA 4.0 ile dağıtılır. Bunlar Commons fotoğraflarından
  türetilmiştir; kaynak görselin yazarı ve yapılan değişiklik `CREDITS.csv`'dedir.

Kullanırken lütfen görsellerin yazarlarına `CREDITS.csv`'deki bilgilerle atıf yapın.

Bu veri setini şöyle anabilirsiniz: `Fatma Nur Karagöz, "Motifin Dili: Anadolu Kilimi Görselleri", 2026.`

## Proje

- Kaynak kod (MIT lisansı): https://github.com/fatmanurkaragozz/Motifin-Dili
- Sanal kilim müzesi (bu kilimlerin 21'i, motifleri ve kaynaklı yorumlarıyla): https://fatmanurkaragozz.github.io/Motifin-Dili/
