# Sonuçlar

Tüm ölçümlerin tek yerde özeti (2026-12-05). Her bölümün altında sayıların geldiği dosya ve onu
üreten script yazar. Yöntem gerekçeleri için `kararlar.md`'ye (K-0xx), yeniden üretmek için
`README.md`'ye bakın.

## 1. Veri seti

| Bölüm | Commons | Satıcı (iç kullanım) | Toplam |
|---|---|---|---|
| frontal (karşıdan) | 53 | 8 | 61 |
| oblique (eğik) | 12 | 9 | 21 |
| kismi (bir bölümü görünür) | 63 | 3 | 66 |
| **Toplam** | **128** | **20** | **148** |

- Commons lisansları: CC BY-SA 4.0 (117), kamu malı (6), CC BY-SA 3.0 (5).
- Sentetik: 53 Commons frontal kilimden 265 görsel (kaynak başına 2 `tam`, 1 `kismi_kenar`, 1 `orta`,
  1 `zor_arka_plan`) ve 25 çoklu sahne (62 kilim). Satıcı görselleri sentetiğe kaynak olmaz.
- Elle doğruluk: 53 frontal + 21 oblique köşe kaydı; 21 kilimde 503 motif kutusu.
- Met Müzesi verisi kullanılmadı (K-015).

## 2. Perspektif düzeltme (K-017)

**Ölçüt.** Köşe hatası = sıralı dört köşe arasındaki ortalama uzaklık. Başarı = köşe hatası
< köşegenin %1'i. Köşe bulunamayan görsel başarısız sayılır.

| Köşe bulma varyantı | Sentetik `tam` (106) | Sentetik `zor_arka_plan` (53) | Gerçek, bağımsız (42) | Gerçek, öneri kabul (14) |
|---|---|---|---|---|
| Ham maske (`yok`) | %51,9 | %32,1 | **%28,6** | %100 |
| Zemin soyma (`maske`) | %72,6 | %28,3 | – | – |
| Kontrast kapılı soyma (`kontrast`) | %67,9 | %34,0 | %23,8 | %100 |
| Düz kenara yapıştırma (`duz_kenar`) | %83,0 | **%45,3** | %19,0 | %78,6 |
| **Düz kenar + kontrast (varsayılan)** | **%83,0** | %39,6 | %26,2 | %85,7 |
| Ham maske + GrabCut (`yok_grabcut`) | %63,2 | %35,8 | %26,2 | %85,7 |

- "Öneri kabul": gerçek doğru cevabı, otomatik öneri olduğu gibi kabul edilerek oluşmuş 14 görsel. Bu
  satırlar öneriyi üreten yönteme doğru yanlıdır. Bu yüzden asıl gerçek ölçüt "bağımsız" sütunudur.
- Varsayılan yöntem sentetikte en iyi, gerçekte ham maskeye yakın. Gerçek fotoğrafta otomatik köşe
  bulma 4 görselin yaklaşık 1'inde başarılı. `--manual-corners` yedeği bu yüzden var.
- Varsayılanla gerçek fotoğraf kırılımı: frontal %30,2 (53), oblique kadrajda %50 (14), oblique köşesi
  kadraj dışında %0 (7).
- Arka plana göre (sentetik `tam` + `zor`, ≤10 px başarı): beton %70, duvar %74, ahşap %39,
  koyu ahşap %37, benzer renk %38, desenli zemin %0.
- **Mod C** (köşesiz, döndürme) açı hatası medyanı: `kismi_kenar` 1,9°, `orta` 4,2°. Doğru mod seçimi:
  `tam` %98, `orta` %89, `kismi_kenar` %81, `zor_arka_plan` %76.
- **Çoklu kilim** (25 sahne, 62 kilim): kilim sayısı doğruluğu %80, eşleşen kilim oranı %92, IoU
  medyanı 0,92, köşe hatası medyanı 20 px.

Kaynak: `outputs/eval/ozet_<varyant>.json` (çoklu kilim: `ozet_yok.json`), `perspektif_karsilastirma.png`
(`scripts/eval_perspective.py --refine <varyant>`, `scripts/plot_perspective.py`).

## 3. Frekans süzgeci ve renk kuantalama (K-018)

53 düzleştirilmiş Commons kilimi; değerler kilim başına medyan.

| Süzgeç | K | ΔE00 ort. | ΔE00 %95 | Sınır pikseli oranı | Kırıntı / MP |
|---|---|---|---|---|---|
| Yok | 11 | 8,06 | 20,91 | 0,447 | 98 113 |
| **Otomatik σ (varsayılan)** | 11 | **7,19** | 16,41 | 0,305 | 20 744 |
| Sabit 3 px | 9 | 8,26 | 17,79 | 0,168 | 2 731 |

- Otomatik σ = 0,0015·√(G·Y), 1-4 px aralığında. Hem renge sadakati (ΔE00) hem temizliği iyileştiriyor.
  3 px daha temiz ama renk kaybediyor (K düşüyor).
- K seçimi: otomatik (K=12 + ΔE00<8 birleştirme) 5-12 arası, çoğu 10-12. Dirsek yöntemi 5-7,
  silhouette çoğunlukla 3 seçti; ikisi de vurgu renklerini kaybettirdiği için yalnız tanı amaçlı.
- Kararlılık (aynı kilimin sentetik fotoğrafı): K aynı %58,5, K farkı medyanı 0, palet ΔE00 medyanı 2,6,
  piksel ΔE00 medyanı 4,8.
- Motif tekrar aralığı (otokorelasyon): 53 kilimin 21'inde yatay (medyan 157 px), 19'unda dikey
  (medyan 185 px) bulundu.

Kaynak: `outputs/eval/ozet_kuantalama.json` (`scripts/eval_quantize.py`).

## 4. Morfoloji ve yeniden oluşturma (K-019)

| Temizlik | ΔE00 ort. | Sınır oranı | Kırıntı / MP | Bileşen | SVG nokta | SVG (kB) |
|---|---|---|---|---|---|---|
| Yok | 7,21 | 0,269 | 9 979 | 3 276 | 31 365 | 273 |
| **Çoğunluk filtresi (varsayılan)** | 7,24 | 0,229 | 4 269 | 3 429 | 25 657 | 227 |
| Açma-kapama | 7,26 | 0,225 | 4 261 | 3 403 | 25 713 | 226 |

Çoğunluk filtresi renge sadakati bozmadan kırıntıları yarıdan fazla azaltıyor. SVG nokta sayısı %18,
dosya boyutu %17 azalıyor.
Açma-kapama ile neredeyse aynı; çoğunluk filtresi tek parametreli olduğu için seçildi.

Uçtan uca yeniden çizim (sentetik fotoğraf → işlem hattı → çizim, temiz kaynağın çizimiyle karşılaştırma,
medyan):

| Köşeler | Zorluk | SSIM (ham düzeltilmiş) | SSIM (yeniden çizim) | ΔE00 (yeniden çizim) |
|---|---|---|---|---|
| Doğru | kolay | 0,991 | 0,959 | 2,62 |
| Doğru | orta | 0,971 | 0,920 | 5,75 |
| Tahmin | kolay | 0,489 | 0,566 | 7,44 |
| Tahmin | orta | 0,459 | 0,544 | 9,21 |

Doğru köşelerle yeniden çizim kaynağa çok yakın. Asıl hata kaynağı köşe bulma.

Kaynak: `outputs/eval/ozet_morfoloji.json` (`scripts/eval_morphology.py`).

## 5. Motif tanıma (K-020, K-024, K-026)

**Veri.** 21 kilim, 503 motif kutusu, 900 negatif aday. Etiketler iki turda oluştu: Claude önerdi, kullanıcı
kontrol etti (1. tur 15 kilim: 155/160 öneri kabul, 90 kullanıcı kutusu; 2. tur 6 kilim: 80/89 kabul, 9 sınıf
düzeltmesi, 169 kullanıcı kutusu). Değerlendirme: kilim grubuna göre gruplanmış 5 katlı çapraz doğrulama;
aynı kilimin farklı fotoğrafları (S3, S7, S8) aynı grupta. Tek kilimde kalan ve ölçülemeyen sınıf: haç.
12 sınıf ölçüldü.

| Öznitelik ve model | Doğruluk | Makro-F1 | Motif kesinliği | Motif duyarlılığı |
|---|---|---|---|---|
| Çoğunluk tabanı | %17,3 | 0,03 | – | – |
| **Klasik, k-NN (işlem hattı)** | %37,4 | 0,31 | 0,62 | 0,61 |
| Klasik, SVM | %39,6 | 0,29 | 0,77 | 0,34 |
| Klasik + çoğaltma, k-NN | %38,4 | 0,33 | 0,50 | 0,81 |
| Klasik + şablon, k-NN | %38,4 | 0,32 | 0,61 | 0,63 |
| DINOv2, k-NN | %34,0 | 0,29 | 0,68 | 0,59 |
| Birleşik, k-NN | %37,8 | 0,34 | 0,68 | 0,70 |
| Birleşik + çoğaltma, k-NN | %39,6 | 0,38 | 0,59 | 0,85 |

- DINOv2 (hazır eğitilmiş ağ, yalnız öznitelik) tek başına klasiği geçmedi; birleşim küçük bir artış verdi.
- Çoğaltma (eğitim katında aynalama + 180°) makro-F1'i ve duyarlılığı artırıyor, kesinliği düşürüyor.
- Commons çizim şablonları (yalnız eğitim) ölçüm gürültüsü düzeyinde katkı (+0,01).
- 15 kilim / 8 sınıftaki eski ölçüm (%51,4, taban %23,1) bununla doğrudan karşılaştırılamaz.

| Sınıf | Kutu | Kilim | F1 klasik k-NN | F1 birleşik k-NN |
|---|---|---|---|---|
| göz | 49 | 6 | 0,61 | 0,59 |
| küpe | 86 | 5 | 0,52 | 0,54 |
| akrep | 44 | 5 | 0,51 | 0,48 |
| el, parmak, tarak | 80 | 13 | 0,45 | 0,53 |
| muska | 9 | 2 | 0,43 | 0,43 |
| kurt ağzı | 25 | 5 | 0,41 | 0,11 |
| hayat ağacı | 24 | 5 | 0,41 | 0,40 |
| su yolu | 4 | 2 | 0,29 | 0,80 |
| koçboynuzu | 81 | 4 | 0,09 | 0,12 |
| yıldız | 37 | 3 | 0 | 0,05 |
| çengel | 41 | 5 | 0 | 0 |
| elibelinde | 17 | 2 | 0 | 0 |

- Aday kapsaması: etiket kutularının %58'i IoU ≥ 0,5, %83'ü IoU ≥ 0,3 ile bir adayla yakalanıyor.

Kaynak: `outputs/eval/ozet_motif*.json`, `motif_karsilastirma*.csv`
(`scripts/train_motifs.py --oznitelik klasik,dinov2,birlesik [--cogaltma] [--sablon]`).

## 6. Bilgi tabanı (K-021, K-023, K-024)

21 motif, 62 yorum, 7 tema. 16 yorum doğrudan okunan kaynaktan: Kültür Portalı (6), Oyman 2019 (9),
Ünal 2009 (1). 46 yorum ikincil atıf: Erbek, Hull, Özyurt, kilim.com (Wikipedia üzerinden), Alp 2000
(Oyman üzerinden); künye ve sayfa birincil kaynaktan doğrulanmalı. Kaynak denetiminde Erbek'in yılı (1998 →
1990) ve yıldız yorumunun kaynağı (Erbek → kilim.com) düzeltildi. Kaynaksız yorum yok.

Kaynak: `data/bilgi_tabani.json`, `src/knowledge.py:verification_report`, `src/narrative.py`.

## 7. Toplu koşu (148 görsel)

0 hata. Görsel başına medyan 2,9 sn, toplam 7,2 dk (3 çekirdek).

| Tür | Mod A (köşe bulundu) | Mod C (döndürme) | Motif tespiti (medyan) |
|---|---|---|---|
| frontal (61) | 42 | 19 | 91 |
| oblique (21) | 10 | 11 | 102 |
| kismi (66) | 9 | 57 | 77 |

- 2 fotoğrafta birden fazla kilim bulundu (2 ve 3 kilim).
- Toplam 13 088 tespitin %28'i koçboynuzu: sınıflandırıcı en çok etiketi olan ama en az genellenen sınıfa
  kayıyor (15 kilimlik modelde aynı yanlılık göz sınıfındaydı). Bu sayılar doğruluk değil, yalnız dağılımdır.
- Mod ve renk sayısı seçimleri motif modeli değiştiğinde değişmedi (148 görselde aynı).

Kaynak: `outputs/toplu_ozet.csv` (`scripts/batch_run.py --yeniden`).

## 8. Sanal müze (K-025)

Yerel FastAPI sunucusu + Three.js arayüzü; 21 kilimlik 3D salon, yaklaşınca açılan panel (fotoğraf, motif
kutuları, dijital çizim, palet, kaynaklı anlatı, atıf), "kilimini yorumlat" (yükleme → köşe düzeltme → işlem
hattı). Testler: `tests/test_server.py` (6), `tests/test_narrative.py` (9), `tests/test_deep_features.py` (4).

## 9. Başlıca sınırlamalar

- Gerçek fotoğrafta otomatik köşe bulma zayıf (bağımsız alt kümede ~%26). Desenli ve kilime benzer
  renkli zeminlerde maske kilimi zeminden ayıramıyor.
- Motif verisi küçük (21 kilim). Haç ölçülemedi; koçboynuzu, çengel, elibelinde ve yıldız neredeyse hiç
  tanınmıyor. Hazır eğitilmiş ağ öznitelikleri de bunu çözmedi; sorun daha çok veri azlığı ve sınıf içi çeşitlilik.
- Motif etiketlerinin %47'si Claude önerisi olarak başladı ve kullanıcı uzman değil.
  Kullanıcı her kutuyu kontrol etti, ama etiketlerde öneriye doğru bir yanlılık olabilir (en önemli geçerlilik sınırlaması).
- Bölge bilgisi çoğu görselde belirsiz; bölgeye göre yorum ayrımı sınırlı.
- Bilgi tabanındaki yorumların çoğu ikincil atıf; kütüphanede doğrulanmalı.
