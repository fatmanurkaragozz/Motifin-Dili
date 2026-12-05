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
- Elle doğruluk: 53 frontal + 21 oblique köşe kaydı; 15 kilimde 245 motif kutusu.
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

## 5. Motif tanıma (K-020)

**Veri.** 15 kilim, 245 motif kutusu (155'i Claude önerisi olup kullanıcı kontrolünden geçti, 90'ı
kullanıcının çizdiği), 490 negatif aday. Değerlendirme: kilim grubuna göre gruplanmış 5 katlı çapraz
doğrulama. Aynı kilimin kutuları aynı katta kalır.

Yalnız tek kilimde görülen 5 sınıf ölçülemedi: akrep, elibelinde, haç, muska, su yolu. Tür ölçümü kalan
8 sınıfta yapıldı.

| Model | Doğruluk | Makro-F1 |
|---|---|---|
| Çoğunluk sınıfı tabanı | %23,1 | 0,047 |
| **k-NN (k=3, varsayılan)** | %51,4 | **0,416** |
| SVM (RBF) | %52,4 | 0,337 |

| Sınıf | Kutu | Kilim | F1 k-NN | F1 SVM |
|---|---|---|---|---|
| göz | 48 | 5 | 0,81 | 0,78 |
| el, parmak, tarak | 47 | 8 | 0,63 | 0,73 |
| küpe | 19 | 2 | 0,61 | 0,53 |
| kurt ağzı | 22 | 4 | 0,52 | 0,47 |
| hayat ağacı | 12 | 3 | 0,47 | 0 |
| yıldız | 7 | 2 | 0,29 | 0,18 |
| çengel | 39 | 4 | 0 | 0 |
| koçboynuzu | 14 | 2 | 0 | 0 |

- Tespit ("motif mi?"): k-NN kesinlik 0,59, duyarlılık 0,55. SVM kesinlik 0,85, duyarlılık 0,21.
  İşlem hattında dengeli olduğu için k-NN kullanılıyor (güven eşiği 0,5, NMS 0,3).
- Aday kapsaması: etiket kutularının %57'si IoU ≥ 0,5, %85'i IoU ≥ 0,3 ile bir aday bölgeyle yakalanıyor.
  Yani hatanın bir kısmı sınıflandırıcıdan değil, aday bölge çıkarımından geliyor.

Kaynak: `outputs/eval/ozet_motif.json`, `motif_karisiklik_{knn,svm}.png` (`scripts/train_motifs.py`).

## 6. Bilgi tabanı (K-021)

21 motif, 33 yorum. 7 yorum doğrudan okunan kaynaktan (Kültür Portalı 6, Ünal 2009 sunumu 1). 26 yorum ikincil atıf (Erbek, *Kilim Catalogue No. 1*;
Hull 1993, Özyurt, kilim.com; Wikipedia üzerinden): künye ve sayfa birincil kaynaktan doğrulanmalı.
26 ikincil atıf Wikipedia metniyle tek tek karşılaştırıldı (2026-12-05): yıldız yorumunun kaynağı Erbek değil
kilim.com olarak düzeltildi; tarak, haç, sandık ve ejder yorumları sayfa metnine uyduruldu.
Kaynaksız yorum yok.

Kaynak: `data/bilgi_tabani.json`, `src/knowledge.py:verification_report`.

## 7. Toplu koşu (148 görsel)

0 hata. Görsel başına medyan 3,0 sn, toplam 7,2 dk (3 çekirdek).

| Tür | Mod A (köşe bulundu) | Mod C (döndürme) |
|---|---|---|
| frontal (61) | 42 | 19 |
| oblique (21) | 10 | 11 |
| kismi (66) | 9 | 57 |

- 2 fotoğrafta birden fazla kilim bulundu (2 ve 3 kilim).
- Görsel başına medyan 72 motif tespiti. Toplam 11 006 tespitin %37'si "göz": sınıflandırıcı göz sınıfına
  kayıyor. Bu sayılar doğruluk değil, yalnız dağılımdır; gerçek fotoğraflarda motif etiketi yok.
- Mod A sonuçlarının ne kadarının doğru köşe olduğu bu koşuda ölçülmedi (bkz. bölüm 2).

Kaynak: `outputs/toplu_ozet.csv` (`scripts/batch_run.py`).

## 8. Başlıca sınırlamalar

- Gerçek fotoğrafta otomatik köşe bulma zayıf (bağımsız alt kümede ~%26). Desenli ve kilime benzer
  renkli zeminlerde maske kilimi zeminden ayıramıyor.
- Motif verisi küçük (15 kilim). 5 sınıf ölçülemedi; çengel ve koçboynuzu hiç tanınmadı.
- Motif etiketlerinin %63'ü Claude önerisi olarak başladı. Kullanıcı kontrol etti, ama etiketlemede
  öneriye doğru bir yanlılık olabilir.
- Bölge bilgisi çoğu görselde belirsiz; bölgeye göre yorum ayrımı sınırlı.
- Bilgi tabanındaki yorumların çoğu ikincil atıf; kütüphanede doğrulanmalı.
