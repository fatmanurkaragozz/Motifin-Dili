# Karar Kayıtları

Projedeki önemli yöntem ve düzen kararları ile gerekçeleri. Raporda yöntem tercihlerini
savunmak için tutulur. Her kayıt: **Karar**, **Neden**, **Alternatif** (neden seçilmedi).

---

### K-001 · 2026-12-01 · Görseller git'e alınmaz
- **Karar:** `kilim_dataset/` altındaki hiçbir görsel ve `outputs/` içeriği repoya girmez.
  Yalnızca kod, `metadata.csv`, aday CSV'leri ve sentetik köşe kayıtları izlenir.
- **Neden:** Satıcı fotoğrafları telifli ve lisansı belirsiz. Repo herkese açık olabilir.
  Görseller büyük ve script'lerle yeniden üretilebilir (kaynak URL'leri CSV'de).
- **Alternatif:** Git LFS. Telif sorununu çözmez, gereksiz karmaşıklık ekler.

### K-002 · 2026-12-01 · Yerel çalışma, Python 3.14 + venv
- **Karar:** Proje yerelde (Apple M5, 16 GB) `.venv` sanal ortamında çalışır. Python 3.14 kullanılır.
- **Neden:** Klasik yöntemler hafiftir (görsel başına saniyeler). Elle köşe seçimi (OpenCV fare
  penceresi) ve LabelMe etiketleme Colab'da çalışmaz. İşleme çözünürlüğü uzun kenarda 2000 px ile
  sınırlanır (`src/config.py`).
- **Alternatif:** Google Colab. GPU yalnızca derin öğrenmede gerekir, o da planda yok.

### K-003 · 2026-12-01 · `bolge` değer sözlüğü
- **Karar:** `metadata.csv` içindeki `bolge` sütunu üç değerden birini alır: belirli il/bölge adı
  (ör. `Konya`), `Anadolu-genel` (Türk/Anadolu olduğu belli ama yöresi belli değil) ya da `belirsiz`.
- **Neden:** Kafkas ve İran kilimleri görsel olarak karışabilir. Kaynakta Türk/Anadolu kökeni
  geçmeyenler veya köken bilgisi çelişenler `belirsiz` olur ve **test setine konmaz**.

### K-004 · 2026-12-01 · Commons'ta taranan kategoriler
- **Karar:** Taranan kategoriler: `Turkish kilims` (derinlik 1, üç müze alt kategorisiyle birlikte),
  `Kilims` (yalnızca doğrudan dosyaları) ve `Kilim motifs` (veri setine değil, şablon ve bilgi
  tabanı adayı olarak). Hariç tutulan alt kategoriler: *Pirot Kilim* (Sırbistan), *Kilims of Tunisia*,
  *Kilim (Egyptian carpet)*, *Jajim*, *Grave of Rudolf Nureyev*.
- **Neden:** Hariç tutulanlar Anadolu dışı kökenli ya da kilimle ilgisiz.
  `Turkish kilims` içinde bile Kafkas kilimleri ("Caucaso, tappeto kilim") bulunduğu için
  kategoriye güvenilmez. Köken anahtar kelimeyle ayrıca kontrol edilir (K-005).

### K-005 · 2026-12-01 · Aday ön etiketleme kuralları (`collect_commons.py`)
- **Karar:** Her adaya otomatik `on_durum` atanır. Nihai seçim elle yapılır.
  - `motif_ornegi`: Yalnızca `Kilim motifs` kategorisinden gelen dosya (şablon adayı).
  - `ele`: Raster değil (SVG, PDF, video) veya kısa kenar < 800 px.
  - `belirsiz`: Karışık köken işareti var (Caucasus/Kafkas/Persian/Iran/Shirvan/Kazak…) ya da
    hiçbir Türk/Anadolu işareti yok.
  - `aday`: Geri kalanlar.
- **Neden:** Spec'teki seçme kriterleri (köken, çözünürlük) otomatik kontrol edilebilen kısımlarıyla
  uygulanır. Dört köşenin görünmesi ve filigran olmaması gibi kriterler elle kontrol edilir.
- `paylasilabilir`: CC0, PD, CC BY, CC BY-SA, GFDL ve FAL → `evet`. Diğerleri (ör. Flickr'ın
  "No restrictions" etiketi) temkinli olarak → `belirsiz`.
- **Türkmen istisnası:** "Türkmen" Anadolu'da yerel dokuyucu grup adı olarak da geçer
  (ör. Aksaray kilimi açıklaması). Bu yüzden tek başına karışık köken sayılmaz, yalnızca
  "Turkmenistan" sayılır.
- **Arama terimi kanıt değildir:** Bir dosyanın "Konya kilim" aramasında çıkması onu Konya kilimi
  yapmaz. Köken işareti yalnızca dosyanın kendi başlık, açıklama ve kategorilerinden ve
  `Turkish kilims` kategori ağacına üyelikten çıkarılır. Yalnızca aramadan gelip başlığında veya
  kategorisinde "kilim" geçmeyen dosyalar `ele` olur.

### K-006 · 2026-12-01 · HTTP istek kuralları
- **Karar:** Generic `User-Agent` (kişisel bilgi yok; `COLLECTOR_CONTACT` ortam değişkeniyle
  iletişim eklenebilir), istekler arası 2 sn, `maxlag=5`, 429/503/boş yanıtta üstel geri çekilme.
- **Neden:** Planlama sırasında Commons arama API'si art arda 4-5 istekten sonra boş yanıt döndü.

### K-007 · 2026-12-01 · Commons'tan standart küçük resim (1920 px) indirilir
- **Karar:** `raw/` klasörüne Commons'un standart küçük resim genişliği (1920 px) iner. Bu genişlikte kısa
  kenarı 800 px'in altına düşen çok yatay kilimler 3840 px olarak, orijinali daha dar olanlar olduğu
  gibi indirilir. Her dosyanın varyantı `candidates/downloads_commons.csv` ve `metadata.csv`'nin
  `not` alanında yazar. Yasak gelmeden önce inen ilk 6 dosya orijinaldir.
- **Neden:** Wikimedia, orijinallerin toplu indirilmesini 6 dosyadan sonra HTTP 429 ve 10 dakikalık
  yasakla durdurdu. Hata sayfası açıkça standart küçük resim boyutlarının kullanılmasını istiyor
  (https://www.mediawiki.org/wiki/Common_thumbnail_sizes). İşlem hattı zaten uzun kenarı 2000 px'e
  indirdiği için (K-002) 1920 px genişlik yöntemsel bir kayıp getirmez. Toplam indirme 1,6 GB'tan
  yaklaşık 300 MB'a düşer.
- **Kısıt (raporda belirtilecek):** Çok ince dokuma dokusu düşük çözünürlükte örtüşmeye (aliasing)
  uğrayabilir. FFT analizinde bu göz önünde tutulacak.
- **Alternatif:** noc@wikimedia.org ile görüşüp orijinal indirme izni almak. 2 haftalık takvime sığmaz.

### K-008 · 2026-12-01 · `metadata.csv`'ye `kilim_grubu` sütunu eklendi
- **Karar:** Spec'teki 10 sütuna ek olarak `kilim_grubu` sütunu tutulur. Aynı kilimin farklı
  fotoğrafları aynı kodu taşır. Varsayılan değer görselin kendi id'sidir.
- **Neden:** Commons adaylarının 136'sı 26 çekim serisinden geliyor (ör. aynı sergiden 40 fotoğraf).
  Aynı kilim hem eğitimde hem testte olursa motif tanıma ve perspektif sonuçları olduğundan iyi
  görünür. Gruplanmış çapraz doğrulama ve sentetik set bölmesi bu sütunla yapılır. `imagehash`
  yalnızca neredeyse aynı kareleri yakalar, farklı açılardan çekilmiş aynı kilimi yakalamaz.

### K-009 · 2026-12-01 · Güvenilirlik ve yöre önerisi kuralları
- **Karar:** Başlıkta, açıklamada ya da kategoride müze, sergi, koleksiyon veya Vakıf Eserleri geçiyorsa
  `guvenilirlik=yuksek`, aksi halde `dusuk` önerilir. Yöre önerisi yalnızca "from X", "regione di X"
  ve "X kilim(i)" gibi köken bildiren kalıplardan otomatik doldurulur. Metinde yalnızca şehir adı
  geçiyorsa (çoğunlukla müzenin bulunduğu yer, ör. "Konya … Müzesi") öneri "?" ile gösterilir ve
  otomatik doldurulmaz. Nihai karar elle verilir.
- **Neden:** Spec'e göre köken bilgisi müze/arşiv kaydından geliyorsa yüksek, satıcıdan geliyorsa
  düşük güvenilirliktedir. Müzenin bulunduğu şehir kilimin yöresi değildir.

### K-010 · 2026-12-01 · Çok kilimli fotoğraflar kırpılarak kullanılır
- **Karar:** Birden fazla kilim içeren fotoğraflar seçimde `çoklu` olarak işaretlenir.
  `scripts/crop_multi.py` ile dört köşesi görünen her kilim kenarında biraz pay bırakılarak ayrı
  görsel olarak kırpılır (`kilim_dataset/crops/`). Her kırpıntı kendi id'si
  (`commons_<pageid>_k<n>`) ve türüyle (frontal/oblique) metadata'ya girer. Kırpma koordinatları
  `candidates/crops_commons.csv`'de, kaynak bilgisi `not` alanında saklanır. Kısa kenarı 800 px'in
  altında kalan kırpıntılar alınmaz.
- **Neden:** Perspektif düzeltme görüntüdeki en büyük konturu kilim kabul eder. Tek görüntüde
  birden fazla kilim olması yöntemi yanıltır. Müzelerde yan yana asılı kilimler genelde karşıdan
  çekildiği için kırpılınca iyi frontal örnekler verir. raw/ değişmez, kırpma tekrarlanabilir.
- **Kısıt:** Yöre bilgisi fotoğraf düzeyinde girilir. Aynı fotoğraftaki kilimler farklı yörelerden
  olabilir, gerekirse metadata'da tek tek düzeltilir. Yayımlamada kırpıntılar uyarlama sayılır,
  bu yüzden atıfta "kırpıldı" notu verilir (CC BY-SA).

### K-011 · 2026-12-01 · Ön işaretleri Claude önerdi, nihai kararı kullanıcı verir
- **Karar:** 198 Commons görselinin hepsine Claude baktı (12'li küçük resim tabakaları, kararsız kalınan
  22 görsel için büyük boyut). Her görsele frontal/oblique/ele önerisi, güven düzeyi (yüksek/orta/düşük),
  gerekçe ve gerekiyorsa aynı-kilim kodu verildi (`candidates/oneriler_claude.csv`). Öneriler seçim
  sayfasında ön işaret olarak gelir. Kullanıcı her birini onaylar ya da değiştirir. Dışa aktarılan
  seçimde her kararın kaynağı (`kaynak`: claude/user) ve özgün öneri (`oneri`) saklanır.
- **Neden:** 198 görseli elle tek tek işaretlemek zaman alıyor. Öneriler işi hızlandırıyor, insan
  kontrolü kaliteyi koruyor. Raporda "önerilerin yüzde kaçı kullanıcı tarafından değiştirildi"
  bilgisi verilebilir.
- **Öneri özeti:** 45 frontal, 12 oblique, 141 ele. Elenenlerin çoğu düğümlü halı (Antalya serisi), detay
  çekimi (Darphane serisi), vitrinde katlı/serili parça (Kars serisi) ya da ucu kadraj dışında kalan
  uzun kilim. Oblique sayısı hedefin (≈20) altında. Açık, elle toplanacak satıcı fotoğraflarıyla kapanacak.

### K-012 · 2026-12-01 · Eğik fotoğraflar için Commons "ortam" taraması
- **Karar:** `collect_commons.py --profile ortam` ile dükkân, çarşı, müzayede ve müze iç mekânı
  kategorileri (`Carpet shops in Turkey`, `Arasta Bazaar`, `Kayseri carpets auction`, `Rug and carpet shops`,
  `Yörük`…) ve terimleri ("kilim interior", "Grand Bazaar carpet shop"…) tarandı. Bu profilde aramadan gelen
  dosyada "kilim" ya da "halı/carpet" kelimesinin açıklamada geçmesi yeterli sayılır. İlk taramadaki
  dosyalar atlanır, sonuçlar `candidates_commons_ortam.csv` dosyasına yazılır.
- **Neden:** İlk seçimde oblique sayısı 12'de kaldı (hedef ≈20). Dükkân ve iç mekân fotoğrafları gerçek
  ortamda, açılı çekildiği için eğik örnek kaynağıdır ve satıcı fotoğraflarının aksine yayımlanabilir.
- **Sonuç:** 264 yeni dosya (121 aday, 76 belirsiz, 67 ele). `Yörük` kategorisindeki adaylar büyük ölçüde
  insan fotoğrafıdır (gelinlik, çocuklar). Konu dışı oldukları ve kişisel görüntü içerdikleri için
  indirme önerisine alınmadı.
- **Kısıt:** Dükkân fotoğraflarında kilimin yöresi belgelenmez. Bu görseller yalnızca perspektif
  düzeltmenin gerçek fotoğraflarda görsel değerlendirmesi için kullanılır, `bolge` en fazla
  `Anadolu-genel` olur. Motif ve yöre analizine girmez.
- Arama sunucusunun "cirrussearch-too-busy-error" yanıtı da geçici hata sayılıp yeniden denenir.
- **İndirme ve inceleme sonucu (K-012 eki):** Onaylanan 62 dosya indirildi (1920 px). Claude'un görsel incelemesine
  göre yalnızca 1'i kullanılabilir (Edirne Müzesi, frontal). Hiç oblique çıkmadı. Dükkân/çarşı/müzayede
  fotoğraflarında kilimler ya çok küçük, ya insanlar ön planda, ya da köşeler kadraj dışında. Sonuç: Commons'ta
  yayımlanabilir gerçek ortam eğik fotoğrafı neredeyse yok. Oblique açığı elle toplanacak satıcı/müzayede
  fotoğraflarıyla kapatılacak, sayısal değerlendirme sentetik setle yapılacak.

### K-013 · 2026-12-01 · Kısmi fotoğraflar: gerçek "kısmi" grubu, sentetik senaryolar, üç modlu perspektif
- **Karar:** Uygulama, kilimin yalnızca bir bölümünün çekildiği fotoğrafları da işleyebilmeli
  (bir kenar görünür / hiç kenar yok). Buna göre:
  1. Seçimde yeni tür **`kismi`**: kilim düz duruyor ama köşeleri ya da kenarları kadraj dışında, ya da
     ortadan yakın çekim. Görseller `kilim_dataset/kismi/` klasörüne gider, `metadata.csv`'de `tur=kismi`
     yazar (spec'teki frontal/oblique'e ek). Daha önce "detay/kenar kesik" diye ele önerilen 67 Commons
     görseli artık `kismi` önerilir. Katlı, serili, kavisli parçalar ve düğümlü halılar yine elenir.
  2. Sentetik sette senaryolar: `tam`, `kismi_kenar` (bazı köşeler kadraj dışında), `orta` (hiç kenar
     yok), `zor_arka_plan` (kilime benzer renk ya da köşeyi örten nesne). Görsel başına 5 versiyon
     (2 tam + 1 kısmi kenar + 1 orta + 1 zor). Her görsel için homografi, görünen köşeler ve senaryo kaydedilir.
  3. Perspektif modülü sırayla üç mod dener ve hangisini kullandığını raporlar: **A** dört köşe →
     homografi; **B** görünen kenarlar ve desen çizgilerinden kaybolma noktaları ile düzeltme (1 günlük
     süre sınırı; yetişmezse raporda sınırlama olarak yer alır); **C** kenar yoksa desen yönlerinden
     döndürme düzeltmesi.
  4. Köşe görünmeyen sentetiklerde ölçüm: gerçek homografi bilindiği için görünen bölgedeki ızgara
     noktalarının yeniden izdüşüm hatası (px) ve SSIM.
  5. Yayın paketi: `real/{frontal,oblique,kismi}`, `synthetic/{tam,kismi_kenar,orta,zor_arka_plan}`,
     `synthetic_index.csv`. Commons'tan türetilen sentetikler CC BY-SA uyarlamasıdır ve yayımlanabilir.
     Satıcı fotoğrafları hiçbir klasörde yayımlanmaz.
- **Neden:** Gerçek kullanıcılar kilimi her zaman tam kadraja almaz. Bu durumların ölçülmesi yöntemin
  sınırlarını sayıyla gösterir.
- **Takvim:** Yaklaşık 1,5-2 gün ek iş. Tampon günden ve gerekirse motif sınıfı 8→6 indirilerek karşılanır.

### K-014 · 2026-12-01 · Çoklu kilim: sahne ayrıştırma ve kilim başına analiz
- **Karar:** Fotoğrafta birden fazla kilim varsa uygulama her birini ayrı bulur, ayrı düzeltir ve
  ayrı analiz eder. Kullanıcıya fotoğraf üstünde K1..Kn kutuları ve kilim başına sonuç kartı sunulur.
  Perspektif modlarının önüne `src/scene.py` (sahne ayrıştırma) eklenir. Yöntem: yerel std doku haritası +
  zemin rengine Lab uzaklığı → Otsu → kapama/delik doldurma/açma → bağlantılı bileşenler → kenar doğruları
  ile köşeler.
- **Kanıt (prototip, No 067):** Üç kilimin üçü de ayrı bulundu, etiketler elendi. İki kilimde köşeler
  kenarlara oturdu. Birinde loş ışıktaki koyu bordür maskeye girmedi; bu yüzden renk sinyali ya da
  GrabCut eklenecek (`notebooks/coklu_kilim_prototip.py`).
- **Ölçüm:** Yaklaşık 20-30 sentetik çoklu sahne (2-3 kilim, duvar zemini, rastgele homografi): kilim sayısı
  doğruluğu, IoU, köşe hatası. Gerçek çoklu fotoğraflarda `crop_multi.py` ile çizilen kutular doğru cevaptır.
- **Öncelik:** Mod A → sahne ayrıştırma → Mod C → Mod B. Değen ya da üst üste binen kilimler (watershed),
  yığılı kilimler ve desenli zemin raporda sınırlama olarak yer alır.
- **Not:** Veri setindeki 800 px kısa kenar kuralı seçme ölçütüdür, uygulamanın sınırı değildir.
  Uygulama daha küçük kırpıntıları da işler (uyarıyla). No 067/068/070'te öneri `ele` → `çoklu` yapıldı.
- **Gözlem (2026-12-01, orijinal 2400 px):** Bergama üç fotoğrafının dokuz parçasından yalnızca üçü
  düz dokuma kilim gibi görünüyor, kalanlar düğümlü halı. Hangi parçanın kırpılacağına kullanıcı karar
  verir. No 068'de birbirine yakın asılmış kilim ve iki halı tek bileşen oldu. Bu, değen kilimler
  sınırlamasının gerçek bir örneğidir.

### K-015 · 2026-12-01 · Met Open Access aday toplama
- **Karar:** `scripts/collect_met.py` Met API'sinden yalnızca metadata okur, görsel indirmez.
  Yalnızca `isPublicDomain=true` (CC0) ve görseli olan nesneler aday olabilir.
- **API değişikliği:** `v1/search` 2026-10-01'de kapatıldı. Arama `v1.1/search` ile, `offset` ve
  `limit` kullanılarak sayfa sayfa yapılır. Ayrıntılar `v1/objects/{id}` ile alınır.
  İstekler arasında 1 sn bekleme var, User-Agent genel (kişisel bilgi yok).
- **Ön etiket:** Commons'taki kurallar (K-005) teknik alanına uyarlandı.
  - Kilim işareti `medium` alanından okunur:
    - Güçlü terimler tek başına yeter: kilim, slit-tapestry, flat-woven, cicim, zili, jijim.
    - Zayıf terimler (tapestry-woven, brocaded, weft-faced, soumak) Osmanlı ipeklilerinde de geçer.
      Bunlar yalnızca halı/kilim sınıfındaki nesnede sayılır.
  - Teknikte yalnızca düğüm/hav geçiyorsa nesne elenir.
  - Köken işareti yalnızca nesnenin kendi alanlarından okunur (başlık, nesne adı, kültür, coğrafya).
    Arama terimi kanıt sayılmaz.
- **Neden:** Met kayıtlarında "kilim" kelimesi çoğu zaman başlıkta geçmez, teknik alanında yazar.
  Müze künyesi güvenilir olduğu için bu kayıtlarda `guvenilirlik=yuksek` olur.
- **Sonuç (2026-12-01, kullanıcı kararı):** Met'ten hiçbir görsel alınmayacak. Taramada yalnızca 3 uygun
  nesne çıktı ve kullanıcı bu kaynağa güven duymadı. Aday listesi (`candidates_met.csv`) ve script
  iz kaydı olarak repoda kalıyor; indirme yapılmadı. Europeana da atlandı (kesme sırasında ilkti).
  Veri seti şimdilik Commons (125 görsel) ile elle eklenecek satıcı fotoğraflarından oluşur.

### K-016 · 2026-12-01 · Sentetik veri seti (Adım 5)
- **Doğru cevap:** 53 frontal kilimin köşeleri kullanıcı tarafından `scripts/mark_corners.py` ile
  doğrulandı (`annotations/corners_frontal.csv`). Köşe tanımı: dokuma gövdesinin köşesi, saçaklar
  hariç. Bir görselde (51677869) kilim kareyi doldurduğu için köşeler görüntü köşeleri alındı.
  128957262'de üst saçak gövdenin üstüne sarktığı için üst kenar görüntünün üst kenarıdır.
- **İlk ölçüm (gerçek frontal):** Otomatik köşe önerisinin (src/scene.py) kullanıcı düzeltmesinden
  sapması: medyan 18,8 px, 53 görselin 21'inde <10 px. Adım 6 bunu iyileştirmeyi hedefler.
- **Üretim:** Kaynak başına 5 senaryo, toplam 265 tekli görsel:
  - tam (kolay): 53 · tam (orta): 53
  - kismi_kenar: 53 (yalnız bir kenar görünür, köşe görünmez; üst 13, alt 13, sol 12, sağ 15)
  - orta: 53 (hiç kenar görünmez)
  - zor_arka_plan: 53 (desenli, benzer renkli ya da koyu ahşap zemin, güçlü fotometrik bozulma)
- **Çoklu sahne:** 25 sahne, 62 kilim. 2-3 kilim, ortak kamera homografisi, müze etiketi
  benzeri plakalar.
- **Saçak:** Tekli görsellerin 136'sına (orta senaryosu hariç, olasılık 0,6) yapay çözgü saçağı
  eklendi. Saçak doğru cevaba dahil değildir; köşe bulma yönteminin saçağa dayanıklılığını sınar.
- **Tekrarlanabilirlik:** Global tohum 42, öğe başına SHA-256 ile türetilmiş tohum. Yeniden
  üretimde indeksler ve görseller bayt düzeyinde aynı çıktı.
- **Sınırlama:** Zeminler prosedürel üretildi (gerçek oda fotoğrafı yok). Perspektif, köşe
  kaydırmalı homografi ile modellendi (kamera iç parametreleri yok). Kumaş kıvrımı ve sarkma yok.

### K-017 · 2026-12-02 · Perspektif düzeltme (Adım 6): yöntem seçimi ve ölçüm
- **Mod A (köşe):**
  - Adaylar doku + zemin rengi maskesinden gelir (`src/scene.py`).
  - Akla yatkınlık denetimi: dışbükeylik, alan oranı, iç açılar. Görüntü sınırına dayanan köşe
    sayısı 2 veya daha fazlaysa aday reddedilir; kilim kadrajı aşıyor olabilir.
  - Kenarlar en dıştaki güçlü düz çizgiye oturtulur (`snap_edges`). Sonuç ancak kenar kontrastı ham
    dörtgeninkinden düşük değilse kullanılır (`refine="duz_kenar_kontrast"`, varsayılan).
- **Mod C (döndürme):**
  - İzdüşüm profili: -45..45° tarama, satır ve sütun ortalamalarının varyansı.
  - Baklava kafesleri çapraz yönde de tepe verir. Bu yüzden en iyi skorun 0,4 katını geçen tepelerden
    0°'ye en yakını seçilir. Varsayım: kamera kabaca kilime hizalı tutulur.
  - 0,4 eşiği aynı sentetik veriye bakılarak seçildi; sonuç iyimser olabilir.
  - Gradyan yönü histogramı denendi ve bırakıldı: JPEG blokları 0°'ye, baklavalar 45°'ye çekiyordu.
- **Mod B (kaybolma noktası):** uygulanmadı. Süre sınırı doldu; raporda sınırlama olarak yazılır.
- **İşlem hattı:** Sahne ayrıştırmada en büyük bölgenin en az %25'i kadar en az 2 bölge varsa her
  kilim ayrı düzeltilir. Tek kilimde önce Mod A denenir. O bulunamazsa `--interactive` ile elle seçim,
  aksi hâlde Mod C uygulanır. `--manual-corners` doğrudan elle seçimdir ve önbelleğe yazılır.
- **Ölçüm** (`scripts/eval_perspective.py`, başarı: köşe hatası < köşegenin %1'i):

  | Grup | Ham maske | Seçilen yöntem |
  |---|---|---|
  | Sentetik tam görünüm (106) | %52 | %83 (medyan 7,3 px) |
  | Sentetik saçaklı (101) | %21 | %57 |
  | Sentetik zor zemin (53) | %32 | %40 |
  | Gerçek, yöntemden bağımsız doğru cevap (42) | %29 | %26 |
  | Gerçek oblique, köşeler kadrajda (14) | %50 | %50 |

  - Mod seçimi doğruluğu:
    - tam %98, zor zemin %76
    - kismi_kenar %81, orta %89
    - köşesi kadraj dışında olan gerçek görsellerde yanlış Mod A %0
  - Mod C açı hatası: kismi_kenar medyan 1,9° (p90 7,5°), orta medyan 4,2° (p90 30°).
  - Çoklu sahne (25 sahne, 62 kilim): kilim sayısı %80 doğru, eşleşme %92, IoU medyan 0,92,
    köşe hatası medyan 20 px.
  - Zemine göre başarı (10 px): düz %89, duvar %74, beton %70, ahşap %37-39, benzer renk %38,
    desenli %0. Kilim üstünde kilim (desenli zemin) bu yöntemle çözülemiyor.
  - SSIM (128 px): seçilen yöntem medyan 0,71; doğru köşelerle üst sınır 0,99. 512 px'te desen ince
    olduğu için birkaç piksel kayma SSIM'i çökertiyor (0,16). Raporda 128 px değeri ve köşe hatası
    birlikte verilir.
- **Yanlılık uyarısı:** Gerçek görsellerin 14'ünde kullanıcı otomatik öneriyi aynen kabul etti. Bu
  görsellerde doğru cevap, ham maske yönteminin çıktısıdır (ham maske orada %100 görünür). Adil
  karşılaştırma yalnızca öneriyi düzeltilen 42 görselde yapıldı.
- **Bulgu (sentetikten gerçeğe boşluk):** Zemin soyma ve düz kenar yakalama sentetik saçaklarda
  belirgin kazanç sağladı ama gerçek fotoğraflara taşınmadı. Sentetik saçaklar seyrek ince ipliklerdir;
  gerçek saçaklar kalın, örgülü püsküllerdir. Gerçek fotoğraflarda zemin dokusu (ahşap zemin, galeri)
  ve zemine benzer açık bordür baskın hata kaynaklarıdır. Gerçek fotoğrafta ilk deneme başarısı ~%30;
  pratikte elle köşe yedeği gereklidir.
- **GrabCut adayı (ham maske + GrabCut):** sentetik tam %63, zor zemin %36, gerçek bağımsız %26.
  265 sentetiğin 70'inde seçildi. Düz kenar yönteminin gerisinde kaldığı ve süreyi artırdığı için
  varsayılan kapalı (`use_grabcut=False`).
- **Karar:** Varsayılan `duz_kenar_kontrast`. Gerekçe: sentetikte büyük kazanç; gerçekte fark tek
  görsel (11'e karşı 12 / 42), gürültü düzeyinde.

### K-018 · 2026-12-02 · Frekans süzgeci ve renk kuantalama (Adım 7)
- **Sıra:** Perspektif → frekans süzgeci → kuantalama. Süzgeç kuantalamadan önce uygulanır.
- **Frekans süzgeci:**
  - Gauss alçak geçiren süzgeç frekans uzayında uygulanır: H = exp(-f²/2f0²). Kenarda yansıtmalı dolgu.
  - Otomatik σ = uzun kenar × 0,0015 (1-4 px aralığında); 1000 px'te 1,5 px, 2000 px'te 3 px.
    f0 = 1/(2πσ).
  - Konvolüsyon teoremi testle doğrulandı: uzamsal Gauss ile ortalama fark < 0,1 (0-255 ölçeği).
  - İdeal alçak geçiren süzgeç halka (ringing) yaptığı için kullanılmadı.
- **Motif tekrar aralığı:**
  - Wiener–Khinchin otokorelasyonu, sıfır dolgulu, örtüşme sayısıyla normalize.
  - Eksen profilinde (±2 px bant içindeki en büyük değer) merkez tepeden sonraki ilk belirgin tepe.
  - Bilinen cevaplı testler: 37×23 rastgele karo, 2° dönmüş 64×48 desen, saf gürültü (tepe yok).
- **Kuantalama:**
  - Lab'da K-means (30k örnek, tohum 42).
  - Otomatik K: K=12 ile aşırı bölme, sonra CIEDE2000 < 8 olan renkler birleştirilir. En yakın çift
    önce, piksel ağırlıklı.
  - Dirsek ve silhouette yalnızca tanı olarak hesaplanır ve raporlanır (`06_k_secimi.png`).
- **Neden dirsek/silhouette değil:**
  - 53 kilimde silhouette 44 kez K=3, dirsek 40 kez K=6 verdi.
  - Görsel karşılaştırmada K=3-6 kilimin küçük alanlı vurgu renklerini (mavi, yeşil, sarı) kaybettiriyor.
    K-means geniş alanları bölmeyi tercih ediyor.
  - Bu vurgu renkleri motif ayrımı için kritik.
- **Birleştirme eşiği:** Eşik 12 ve 16'da zincirleme birleşme oldu: kırmızı kahveye karıştı, bir kilim
  2 renge indi. Eşik 8 vurgu renklerini korudu.
- **Ölçüm** (`scripts/eval_quantize.py`, 53 temiz kaynak, 1000 px, medyan):

  | Süzgeç | K | ΔE00 ort. | ΔE00 %95 | Sınır pikseli oranı | Kırıntı/MP |
  |---|---|---|---|---|---|
  | yok | 11 | 8,06 | 20,9 | 0,45 | 98 bin |
  | otomatik (σ ≈ 1,25) | 11 | 7,19 | 16,4 | 0,31 | 21 bin |
  | σ 3 px | 9 | 8,26 | 17,8 | 0,17 | 2,7 bin |

  - Otomatik süzgeç sadakati de artırıyor, çünkü K-means kümelerini dokuma gürültüsüne harcamıyor.
  - σ 3 daha temiz bölge veriyor ama renk sadakati düşüyor. Kalan kırıntıları morfoloji (Adım 8)
    temizler.
- **Kararlılık:** Kaynak ile sentetik (tam, kolay; doğru köşelerle düzeltilmiş) karşılaştırıldı.
  - K aynı: %58,5.
  - Palet farkı medyan ΔE00 2,6. Piksel başına medyan ΔE00 4,8; fotometrik bozulma dahil.
- **Motif tekrar aralığı bulunan kaynak:** yatayda 21/53, dikeyde 19/53.
- **Güncelleme (2026-12-05, K-019):** Otomatik σ artık √(g×y) × 0,0015 ile hesaplanıyor (önce uzun
  kenar × 0,0015 idi). Yukarıdaki otomatik satırı ve kararlılık sayıları yeni ölçeklemeyle yeniden
  ölçüldü. Tek madalyonlu ya da
  düzensiz kompozisyonda belirgin tepe yok; bu beklenen bir durum.

### K-019 · 2026-12-05 · Morfoloji ve yeniden oluşturma (Adım 8)
- **Ölçek düzeltmesi:**
  - Süzgeç σ'sı ve morfoloji çekirdeği uzun kenara göre ölçekleniyordu. Bu, 6:1 oranlı uzun duvar
    kilimlerinde (2000×330 px) kısa kenara göre aşırı bulanıklık ve kalın çekirdek veriyordu (σ 3 px,
    çekirdek 9).
  - Ölçek artık √(genişlik × yükseklik): aynı kilimde σ 1,2, çekirdek 3. Kare görsellerde fark yok.
  - Fark uçtan uca panelde görüldü, `make_panels.py`.
- **Temizlik:**
  - Kuantalanmış harita bir bölümlemedir, temizlik sonrası da öyle kalır (testli).
  - Çoğunluk (mod) filtresi kullanılır: her renk için k×k kutu süzgeci, en çok oy alan renk; eşitlikte
    mevcut renk korunur.
  - Ardından kırıntı emme: alanı eşiğin altındaki bileşen silinmez, çevresindeki 1 px halkada en
    yaygın renge katılır.
  - Çekirdek ≈ √(g×y) × 0,004; kırıntı eşiği ≈ (√(g×y) × 0,004)² px.
- **Alternatif:** Renk başına açma + kapama.
  - Çakışma kuralı: özgün renk hâlâ kapsıyorsa o korunur; değilse sahiplenen renk alır; boşta kalan
    piksel çoğunluk rengine verilir.
  - Sonuçlar çoğunluk filtresiyle neredeyse aynı (aşağıda). Daha basit olduğu için çoğunluk seçildi.
- **Ölçüm** (`scripts/eval_morphology.py`, 53 kaynak, 1000 px, medyan):

  | Yöntem | ΔE00 ort. | ΔE00 %95 | Sınır oranı | Kırıntı/MP | Bileşen | SVG nokta |
  |---|---|---|---|---|---|---|
  | yalnız kırıntı emme | 7,21 | 16,5 | 0,269 | 10,0 bin | 3276 | 31,4 bin |
  | çoğunluk + emme | 7,24 | 17,3 | 0,229 | 4,3 bin | 3429 | 25,7 bin |
  | açma-kapama + emme | 7,26 | 17,4 | 0,225 | 4,3 bin | 3403 | 25,7 bin |

  - Temizlik kırıntıları yarıdan fazla azaltıyor, SVG'yi %18 küçültüyor.
  - Renk sadakatinden neredeyse hiç kaybettirmiyor: ortalama ΔE00 +0,03.
- **Uçtan uca yeniden çizim** (sentetik tam → düzeltme → süzgeç → kuantalama → temizlik → çizim):
  - Referans, temiz kaynağın aynı hattan geçmiş çizimidir. SSIM gri 256 px'te, ΔE00 piksel başına.

  | Köşe | Zorluk | SSIM ham | SSIM yeniden | ΔE00 ham | ΔE00 yeniden |
  |---|---|---|---|---|---|
  | doğru | kolay | 0,991 | 0,959 | 2,34 | 2,62 |
  | doğru | orta | 0,971 | 0,920 | 5,33 | 5,75 |
  | tahmin | kolay | 0,489 | 0,566 | 8,62 | 7,44 |
  | tahmin | orta | 0,459 | 0,544 | 10,61 | 9,21 |

  - Doğru köşelerle yeniden çizim referansa çok yakın. Ham görüntüye göre küçük kayıp, renk
    azaltmanın bedeli.
  - Tahmin edilen köşelerle SSIM düşüyor: kilim deseni ince olduğu için birkaç piksellik hizalama
    kayması bile SSIM'i düşürür.
  - Bu durumda yeniden çizim ham görüntüden daha tutarlı (SSIM 0,49 → 0,57; ΔE00 8,6 → 7,4).
    Kuantalama gürültüyü ve fotometrik sapmayı bastırıyor.
  - Uçtan uca kalitenin darboğazı perspektif adımıdır (K-017).
- **SVG:**
  - Renk başına dış kontur + delikler (`RETR_CCOMP`), `approxPolyDP` ε = 1,5 px, `evenodd`.
  - Baskın renk arka plan dikdörtgeni olarak çizilir.
  - Yeniden tarandığında etiket haritasıyla %98'den fazla örtüşür (testli).
  - Kilim başına yaklaşık 150-300 KB.
- **Sınırlamalar:**
  - İnce ve küçük alanlı renkler (ör. gri-mavi ince çizgiler) kuantalamada komşu kümeye karışabilir.
  - İşlem hattı halı ile kilimi ayırt etmez: Bergama sahnesinde halılar da kilim gibi işlendi.

### K-020 · 2026-12-05 · Motif sınıfları ve etiketleme yöntemi (Adım 9)
- **Sınıflar:**
  - Tanıma 13 motif + "diğer". Plandaki 8 temel motif: elibelinde, koçboynuzu, kurt ağzı,
    el-parmak-tarak, göz, haç, yıldız, çengel.
  - Kullanıcı kararıyla veri setinde sık görülen 4 motif eklendi: muska, su yolu, akrep, hayat ağacı.
  - Kullanıcının önerisiyle küpe eklendi.
  - Bilgi tabanı 21 motifi kapsar (K-021). Tanınmayanlar uygulamada "diğer" olarak gösterilir.
- **Etiketleme yöntemi:**
  - Kullanıcı motifleri kendisi ayırt etmekte zorlandı. Bu yüzden Claude 11 kilimde 120 öneri kutusu
    hazırladı. Kutular kod ile motif maskesine sıkılaştırıldı.
  - Kullanıcı her kilimi `scripts/label_motifs.py --oneriler` ile kontrol eder: kabul, sil, sınıf
    düzelt, yeni kutu.
  - Her kutunun kaynağı kaydedilir: `claude_oneri`, `kullanici`, `kullanici_duzeltme`. Reddedilen
    öneriler `motifler_reddedilen.csv` dosyasında tutulur.
  - Raporda "etiketler Claude tarafından önerildi, kullanıcı tarafından doğrulandı" diye belirtilir
    ve öneri isabet oranı verilir.
  - Kullanıcının ilk denemede çizdiği 2 kutu, kendi isteğiyle silindi.
- **Araç:** Kullanıcıda rakam tuşları çalışmadı. Sınıf seçimi alt çubuğa tıklayarak da yapılabiliyor.
- **Bilinen risk:** Kum saati biçimli küçük figürler hem elibelinde hem küpe olarak okunabiliyor.
  Kullanıcı motif rehberindeki Commons çizimleriyle karşılaştırarak karar verir.

### K-021 · 2026-12-05 · Bilgi tabanı kaynakları (Adım 10)
- **Kaynak katmanları:**
  - Kültür Portalı ("En Yaygın Kullanılan Anadolu Motifleri", T.C. Kültür ve Turizm Bakanlığı):
    doğrudan okundu. 5 başlık, kaynakça yok, halk inancı dili. GoTürkiye sayfası bunun çevirisi.
  - Wikipedia "Kilim motifs" üzerinden ikincil atıflar:
    - Erbek, *Kilim Catalogue No. 1* (1998), s. 4–30: 21 motifin çoğu.
      - **Düzeltme (2026-12-05):** "1998, May Selçuk" künyesi Wikipedia'dan geliyor ve bağımsız
        kaynaklarla çelişiyor. Uğurlu (2018, *Hars Akademi* 1(1)) kaynakçası "1990, İstanbul: Selçuk A.Ş.
        Yayınları" diyor; sahaf ilanları 1988 ilk baskı ve 1990 gösteriyor; 1995'te yazarın anısına bir
        derleme çıkmış. Bilgi tabanı ve raporda künye 1990 olarak düzeltildi, kimlik `erbek` yapıldı.
        Yıl ve s. 4–30 kütüphanede doğrulanmalı.
    - Hull ve Luczyc-Wyhowska (1993).
    - Özyurt.
  - İkincil atıflar `dogrulama: ikincil_atif` olarak işaretlendi: 26 yorum. Birincil kaynaktan
    (kütüphane) doğrulanmaları gerekir. `knowledge.verification_report` bunları listeler.
- **Kural:** Okunmayan kaynaktan anlam yazılmadı.
  - Aramada görülen ama okunmayan DergiPark makaleleri yorum kaynağı olarak kullanılmadı.
  - Kullanıcının önceki araştırmasındaki küpe/evlilik bağlantısı Erbek atfıyla örtüşüyor.
- **Genel uyarılar:**
  - Motif görünüşü dokuyucuya ve köy ya da aşiret geleneğine göre değişir (Erbek).
  - Anlamlar 20. yüzyılda silikleşmiştir (Wikipedia girişi, kaynaksız).
  - Kullanıcıya her yorumla birlikte gösterilir.
- **Not (2026-12-05):** 168284963 ve 168285555 aynı kilimin iki fotoğrafı; motif etiketlemesi sırasında
  gözle fark edildi. Ham fotoğraflarda kırpım farkı yüzünden pHash eşiği aşılmamıştı. Düzleştirilmiş
  kaynaklarda fark 4'tür. İkisi `kilim_grubu=S7` yapıldı (metadata, synthetic_index, coklu_index);
  gruplanmış değerlendirmede birlikte hareket ederler.
- **Sonuçlar (2026-12-05, `scripts/train_motifs.py`):**
  - **Etiketler:** 15 kilimde 245 kutu.
    - Claude 160 kutu önerdi. Kullanıcı 155'ini kabul etti (%97), 5'ini reddetti, sınıf düzeltmesi
      yapmadı; 90 kutuyu kendisi ekledi.
    - Kabul, uzman doğrulaması değil kullanıcı kontrolüdür; raporda böyle belirtilir.
    - Kullanıcı bir kilimi yanlışlıkla atladı (s); öneriler geri yüklendi ve "kilimi atla" iki
      basışa bağlandı.
  - **Negatif örnekler:** 490 aday; hiçbir etiketle örtüşmeyen, görsel başına 2 × pozitif.
  - **Gruplanmış CV:** 15 kilim grubu, 5 kat.
    - Ölçülebilen 8 sınıf (en az 2 kilim): göz, el-parmak-tarak, çengel, kurt ağzı, küpe,
      hayat ağacı, koçboynuzu, yıldız.
    - Tek kilimde kalan 5 sınıf ölçülemedi: akrep, elibelinde, haç, muska, su yolu. Son modelde
      yer alırlar.
  - **Tür sınıflandırması** (8 sınıf):

    | Model | Doğruluk | Makro-F1 |
    |---|---|---|
    | çoğunluk tabanı | %23,1 | 0,05 |
    | k-NN | %51,4 | 0,42 |
    | SVM | %52,4 | 0,34 |

    - k-NN sınıf F1: göz 0,81, el-parmak-tarak 0,63, küpe 0,61, kurt ağzı 0,52, hayat ağacı 0,47,
      yıldız 0,29, çengel 0, koçboynuzu 0.
    - Çengel ve koçboynuzu her kilimde farklı biçimde dokunmuş: S kanca, iri kıvrım ve beyaz Z
      formları var. Model bir kilimden öğrendiğini diğerine taşıyamıyor.
  - **Tespit** (motif mi?):

    | Model | Kesinlik | Duyarlılık |
    |---|---|---|
    | k-NN | 0,59 | 0,55 |
    | SVM | 0,85 | 0,21 |

  - **Aday kapsaması:** Etiket kutularının %57'si IoU ≥ 0,5, %85'i IoU ≥ 0,3 ile bir adayla yakalanıyor.
  - **Karar:** İşlem hattında k-NN kullanılır (`outputs/model/motif_knn.joblib`, güven eşiği 0,5).
    Hem tür F1'i hem tespit duyarlılığı daha dengeli.
  - **Sınırlamalar:**
    - Az etiket.
    - Etiketlenmemiş gerçek motiflerin negatif sayılması (etiket gürültüsü).
    - Tek kilimlik sınıflar.
    - Motif sınırlarının belirsizliği: iç içe motifler, bantlar.

### K-022 · 2026-12-05 · Toplu koşu ve Kaggle dışa aktarım paketi (Adım 11)
- **Toplu koşu** (`scripts/batch_run.py`): 148 görselin hepsi işlem hattından geçti, 0 hata,
  görsel başına medyan 3,0 sn. Özet `outputs/toplu_ozet.csv`. Sonuçlar `docs/sonuclar.md` bölüm 7.
- **Kaggle paketi** (`scripts/export_kaggle.py` → `outputs/kaggle/motifin-dili-kilim/`, ~390 MB):
  - Yalnız Commons görselleri (128) ve onlardan üretilen sentetik set (265 + 25 sahne + 53 kaynak).
    Satıcı görselleri ve ek açıklamalardaki satıcı satırları (`corners_oblique` 9 satır) çıkarılır.
  - Lisans dosya başınadır: gerçek fotoğraflar Commons'taki özgün lisanslarıyla (CC BY-SA 4.0 / 3.0,
    kamu malı), sentetik görseller ve ek açıklamalar CC BY-SA 4.0 ile. BY-SA 3.0 kaynaktan türetilen
    görselin 4.0 ile dağıtılmasına 3.0 lisansı izin verir (sonraki sürüm, aynı öğeler).
  - `CREDITS.csv`: her dosya için yazar, lisans, kaynak bağlantısı ve yapılan değişiklik (BY-SA atıf şartı).
  - Kaggle'daki paket lisansı alanı `CC-BY-SA-4.0`; ayrıntı `LICENSE.txt` ve `CREDITS.csv`'de.
  - `dataset-metadata.json` içinde `isPrivate: true` ve kullanıcı adı yer tutucusu
    (`KULLANICI_ADI`). Yükleme yapılmadı; yayımlama kararı kullanıcınındır.
  - Veri kartı şablonu `docs/kaggle_veri_karti.md`; sayılar paket kurulurken doldurulur.
- **Not:** 4 Commons görselinde yazar "Photo by auctioneer". Dördü de Commons'ta kamu malı olarak
  işaretli (eski kilimin düz fotoğrafı). Yayımdan önce kullanıcıya bildirildi.

### K-023 · 2026-12-05 · Kaynak denetimi (rapor kaynakçası ve bilgi tabanı)
- Rapordaki [6]–[22] akademik künyeleri çevrimiçi kayıtlarla karşılaştırıldı; hata yok. [13]'e cilt
  (vol. 1) eklendi, [17]'de derginin 1973'teki adı (*The Canadian Cartographer*) yazıldı.
- Erbek: Wikipedia'daki "1998, May Selçuk" künyesi bağımsız kaynaklarla çelişiyor; 1990, İstanbul:
  Selçuk A.Ş. Yayınları olarak düzeltildi (ayrıntı K-021 düzeltme notu).
- Hull 1993: doğru (Chronicle Books, ISBN 0-8118-0359-7).
- Özyurt: künye Wikipedia ile tutarlı; özgün PDF bağlantısı ölü, Wayback arşiv kopyası (2024-11-25) eklendi.
  İçeriği açılamadı. Wikipedia onu yalnız elibelinde + koçboynuzu birleşimi cümlesi için gösteriyor;
  bilgi tabanında da yalnız bu yorum ona dayanıyor.
- Kültür Portalı: sayfa yerinde; 6 yorumun 5'i birebir örtüşüyor. Hayat ağacında "gökyüzü = alt dallar ve
  gövde" olarak düzeltildi.
- Wikipedia: 26 ikincil atıf sayfa metni ve atıf numarasıyla karşılaştırıldı. Yıldız yorumunu Wikipedia
  Erbek'e değil kilim.com "Star - Yildiz" sayfasına dayandırıyor; kaynak `kilimcom_yildiz` olarak
  düzeltildi, rapora [24] eklendi. Tarak (yalnız tarak motifi anlatılıyor), haç ("etkisizleştirir"
  çıkarımı kaldırıldı), sandık ("kadınlar"; kaynaksız doğurganlık ibaresi kaldırıldı) ve ejder
  ("ay tutulması") yorumları sayfa metnine uyduruldu.
- **Ek (2026-12-05):** Ünal (2009, ecm25 İstanbul sunumu; Wikipedia kaynak [6]) doğrudan okundu (PDF izin
  parolalı; metin boş kullanıcı parolasıyla, dosya değiştirilmeden çıkarıldı). Elibelinde'ye temkinli bir yorum
  eklendi: "bazı araştırmacılar ana tanrıçanın karşılığı sayar" (slayt 35), `dogrulama: dogrudan`. Bilgi tabanı:
  21 motif, 33 yorum (7 doğrudan, 26 ikincil). Rapora [25] eklendi. Davies (2000) ve Taşkıran (yayımlanmamış
  metin, ~2006) denetlendi; projede kullanılmıyor.

### K-024 · 2026-12-06 · Motif verisinin büyütülmesi, doğrudan kaynak ve derin öğrenme karşılaştırması
- **Etiket (A2):** Claude 6 kilimde 89 öneri kutusu çizdi (kaba kutu + kullanıcının önceki etiketlerinden
  çıkarılan sınıf örnekleriyle tutarlılık kontrolü). Kullanıcı 80'ini kabul etti, 9'unun sınıfını değiştirdi
  ("haç" önerileri → 6 akrep + 3 elibelinde), 169 kutu ekledi, hiçbirini reddetmedi. Toplam 21 kilim, 503 kutu.
  Tek kilimde kalan sınıf yalnız haç; akrep, elibelinde, muska ve su yolu artık ölçülebiliyor.
- **Kopya:** 168284928 = 168285593 (aynı kilimin 2012/2014 fotoğrafı, pHash 12; bilinen kopyalar 4 ve 14)
  → kilim_grubu S8.
- **Doğrudan kaynak (A1):** Oyman (2019, Arış 14, s. 4–22) derginin sitesindeki HTML tam metninden doğrudan
  okundu: 9 yorum (cümle bazında sayfa verilemedi, makale aralığı yazıldı). Oyman'ın aktardığı Alp (2000)
  sınıflandırması 20 motif için ikincil atıf olarak eklendi. Uğurlu (2018) PDF'i okunamadı, kullanılmadı.
  Bilgi tabanı: 21 motif, 62 yorum (16 doğrudan, 46 ikincil), 7 tema.
- **Derin öğrenme (A3):** DINOv2 ViT-S/14 (timm, Hugging Face ağırlıkları, Apache-2.0), yalnız öznitelik;
  eğitim yok. Aynı gruplu katlarla (21 kilim grubu, 5 kat, 12 ölçülebilir sınıf, taban %17,3):

  | Öznitelik | k-NN doğruluk | k-NN makro-F1 | tespit kesinlik / duyarlılık |
  |---|---|---|---|
  | klasik | %37,4 | 0,309 | 0,62 / 0,61 |
  | dinov2 | %34,0 | 0,292 | 0,68 / 0,59 |
  | birleşik | %37,8 | 0,338 | 0,68 / 0,70 |
  | klasik + çoğaltma | %38,4 | 0,330 | 0,50 / 0,81 |
  | birleşik + çoğaltma | %39,6 | 0,376 | 0,59 / 0,84 |

  - Hazır eğitilmiş ağ tek başına klasik öznitelikleri geçmedi. Birleşim küçük bir artış sağladı.
  - Çoğaltma makro-F1'i ve duyarlılığı artırıyor, tespit kesinliğini düşürüyor.
  - 15 kilim / 8 sınıftaki %51,4 ile doğrudan karşılaştırılamaz (sınıf sayısı ve taban farklı).
  - Hâlâ zayıf: koçboynuzu (81 kutu, F1 ~0,1), yıldız (~0), elibelinde (0), çengel (~0). Bu motiflerin
    biçimi kilimden kilime çok değişiyor; az sayıda kilimden genelleme zor.
- **İşlem hattı varsayılanı:** klasik (çoğaltmasız) kalır; diğerleri `--motif-oznitelik` ile seçilebilir.
- Not: scikit-learn 1.9 `SVC(probability=True)` için gelecek sürümde kaldırılacak uyarısı veriyor; sonuçlar
  değişmesin diye şimdilik dokunulmadı.

### K-025 · 2026-12-06 · Sanal kilim müzesi demosu
- Yerel çalışan FastAPI sunucusu + derleme gerektirmeyen web arayüzü (Three.js 0.170.0 yerel kopya).
  3D tek salon (21 kilim, elle kontrol edilmiş etiketler), yaklaşınca açılan panel (fotoğraf / motifler /
  dijital çizim / palet, kaynaklı anlatı, CC BY-SA atıf), liste görünümü yedeği, "kilimini yorumlat"
  (yükleme → köşe önerisi → elle düzeltme → işlem hattı). Giriş yok; yüklenen görsel 15 dk içinde silinir.
- Anlatı yalnız bilgi tabanındaki yorumların aynısından kurulur (src/narrative.py); dil modeli yok.
- Ambiyans: koyu tavan, spot rayları, ışık huzmesi ve haleler; ışık eklemeli dokularla taklit edilir.
- Yükleme alanı ve işlem hattı modeli: klasik (kullanıcı kararı, 2026-12-06).

### K-026 · 2026-12-06 · Motif şablonları (Commons çizimleri)
- 18 Commons "Kilim motifs" çizimi indirildi (13 CC BY-SA 4.0, 5 kamu malı; kilim_dataset/sablonlar/,
  atıf sablonlar.csv). Bir dosya kilim fotoğrafı olduğu için çıkarıldı; çizimler otomatik olarak 30 varyanta
  bölündü (iç içe parçalar atılır; bitişik dört figür eşit sütunlara bölünür).
- Şablonlar yalnız eğitim katına eklenir, hiçbir zaman teste girmez (`train_motifs.py --sablon`).
- Sonuç (klasik, k-NN): doğruluk %37,4 → %38,4, makro-F1 0,309 → 0,318; koçboynuzu F1 0,09 → 0,14;
  yıldız, elibelinde, çengel 0'da kaldı. Kazanç ölçüm gürültüsü düzeyinde: siyah-beyaz çizimler dokuma
  motiflerinden çok farklı (alan farkı). İşlem hattı varsayılanı şablonsuz klasik kalır; sonuç raporda
  karşılaştırma olarak verilir.

### K-027 · 2026-12-06 · Herkese açık yayın: GitHub Pages (yorumlat yalnız yerelde)
- **Karar (kullanıcı):** ana repo herkese açık; kod MIT lisanslı. Müze GitHub Pages'te yayınlanır.
- **Site:** `gh-pages` dalı. `scripts/build_site.py` web/ klasörünü görselleriyle kopyalar ve API ayarını
  `web/js/ayar.js`'ye yazar. Dal tek commit'tir ve her yayında yeniden oluşturulur. Böylece görseller ana
  dalın geçmişine girmez (K-001 korunur). Telefon ve bilgisayar aynı adresi kullanır.
- **"Kilimini yorumlat":**
  - İlk plan, API'yi Hugging Face Spaces'te (Docker, ücretsiz CPU) çalıştırmaktı.
  - Space oluşturma 402 hatasıyla reddedildi: Docker ve Gradio Space'leri artık PRO abonelik istiyor
    (Aralık 2026); ücretsiz olan yalnız statik Space'ler.
  - Diğer ücretsiz sunucular genelde 512 MB bellekle sınırlı. İşlem hattının ölçülen tepe belleği
    300-780 MB, yani sığmayabilir.
  - Kullanıcı kararı: yayındaki sitede "yorumlat" düğmesi ve tanıtım cümlesi hiç gösterilmez
    (`API_TABANI = null`). Özellik yerel sürümde aynen çalışır.
- **Hazır bekleyen sunucu paketi** (sonra bir sunucu bulunursa):
  - `scripts/build_hf_space.py` + `deploy/hf_space/`: torch'suz Docker paketi, 2,2 MB.
  - Sunucu CORS'u yalnız `https://<kullanici>.github.io` kökenine açar. `/api/saglik` ile uyandırılır.
  - En çok 20 analiz tutar (dolunca 503). Erişim günlüğü kapalıdır. Gizlilik notu ayrı sunucuyu belirtir.
  - Yerel doğrulama: site ve API iki ayrı adreste çalıştırıldı, torch/timm/pandas engellendi. Tam akış
    tarayıcıdan geçti (sağlık → yükleme → köşe görseli → analiz → SVG → silme).
  - `test_server` 9/9 (CORS, kapasite ve sağlık testleri eklendi).
- **Alternatifler:**
  - Hugging Face PRO: ücretli.
  - Öğrenci bulut kredisi: hesap doğrulama ve kurulum gerektirir.
  - Tarayıcıda Pyodide: ~50 MB indirme ve teslim öncesi risk.
  - Yorumlat'ı web'de açıklama penceresiyle bırakmak: kullanıcı düğmenin hiç görünmemesini istedi.

### K-028 · 2026-12-06 · Veri setinin Kaggle'a yüklenmesi
- Kullanıcı onayıyla v2 paketi `fatmanurkaragz/motifin-dili-anatolian-kilims` kimliğiyle **gizli** olarak
  yüklendi. Herkese açma kararı ve işlemi kullanıcıda (Kaggle → Settings → Visibility).
- İçerik: 471 görsel (128 Commons fotoğrafı, 265 sentetik, 25 çoklu sahne, 53 düzleştirilmiş kaynak), köşe
  ve motif etiketleri, `CREDITS.csv` (dosya başına yazar, lisans, kaynak), CC BY-SA 4.0. Satıcı görseli ve
  satıcı kaydı yoktur (yüklemeden önce denetlendi).
- Klasörler zip olarak yüklendi (`-r zip`); Kaggle açar ve klasör yapısı korunur.
- Atıf satırı: Fatma Nur Karagöz, "Motifin Dili: Anadolu Kilimi Görselleri", 2026 (kullanıcı kararı).
  Kart, GitHub deposuna ve canlı müzeye bağlantı verir.
- Araç: kaggle 2.2.5 (Apache-2.0). Bildirmediği `six` bağımlılığı (MIT) ayrıca kuruldu.
  Giriş, tarayıcıyla `kaggle auth login` ile yapıldı. Eski paket (v1) daha önce kullanıcı onayıyla silindi.
- **Görünürlük düzenlemesi (2026-12-06, kullanıcı onayı):**
  - Kart iki dilli yapıldı: önce tam İngilizce metin, ardından Türkçe.
  - İngilizce motif adları ve Türkçe klasör/sütun/değer sözlüğü eklendi. "Suggested uses" bölümünde
    `kilim_grubu` ile sızıntısız bölme uyarısı var.
  - Kaggle bilgilerine 9 dosya açıklaması ve tüm sütun açıklamaları eklendi (CSV başlıklarıyla birebir denetlendi).
  - Etiketler: computer vision, object detection, image, art, history.
  - Kaggle sürüm 2 yüklendi. Kullanılabilirlik puanı 4,7 → 7,1 / 10.
  - Öğrenilenler:
    - Kaggle en çok 5 etiket kabul ediyor; 9 etiketle sürüm oluşturma reddedildi.
    - Açıklamayı ilk `<` karakterinde kesiyor (`commons_<pageid>` → 2.538 karakter kalmıştı).
      Yer tutucular `{pageid}` yapıldı; `export_kaggle.py` artık kartta `<` görürse durur.
  - `export_kaggle.py --yalniz-kart` görselleri kopyalamadan yalnız kartı ve Kaggle bilgilerini yeniler.
  - Kapak görseli `outputs/kaggle/kaggle_kapak.jpg`: 8 düzleştirilmiş kilim ve motif kutuları, 1600×800.
    Atfı kartta yazar. Kullanıcı web'den yükleyecek.
- **Başlangıç not defteri (2026-12-06):** `notebooks/kaggle_baslangic.py` (jupytext, İngilizce).
  - İçerik: veriyi yükleme, örnek görseller, köşe ve düzleştirme, sentetik homografi doğrulaması (en büyük fark
    0,019 px), çoklu sahne, motif dağılımı ve kutular, `kilim_grubu` ile sızıntısız bölme, HOG + renk + k-NN tabanı.
    Taban sonucu %32,0 doğruluk, makro-F1 0,17 (çoğunluk %17,1).
  - Kaggle'da `fatmanurkaragz/motifin-dili-getting-started-with-kilims` olarak hatasız çalıştı. Şimdilik gizli:
    herkese açık not defteri telefon doğrulaması istiyor; kullanıcı doğrulayınca açılacak.
  - Notlar:
    - Kaggle not defteri başlığı en çok 50 karakter.
    - Sentetik köşeler, kaynak görselin `(w-1, h-1)` piksel köşelerinin izdüşümüdür; karta yazıldı.
    - `kose_gorunur` metin olarak okunmalı ("0000" sayı olarak okunursa 0'a düşer).
- **Yayın tamamlandı (2026-12-06):**
  - Kullanıcı telefonunu doğruladı; not defteri herkese açık olarak yeniden gönderildi ve Kaggle'da hatasız çalıştı.
  - Kart (yalnız açıklama), not defteri bağlantısı ve sentetik köşe kuralıyla `metadata --update` ile güncellendi.
  - Veri setinin yeni sürümü bilerek yüklenmedi: kaynak ve toplama yöntemi bilgisi sürüme bağlı; yeni sürüm,
    kullanıcının web'den girdiği "Collection Methodology" metnini silebilirdi. Bu yüzden veri setindeki
    README.md dosyası sürüm 2'deki hâlinde kaldı (köşe kuralı ve not defteri bağlantısı yalnız sayfada).
  - README'ye Kaggle rozeti ve bağlantıları, rapora (sonuç bölümü) Kaggle bağlantısı eklendi.

### K-029 · 2026-12-06 · Site simgesi ve bağlantı önizlemesi
- Sorun (kullanıcı): tarayıcı sekmesinde kullanıcının kendi fotoğrafı görünüyordu. Sayfada simge tanımlı
  olmadığı için tarayıcı GitHub'ın kök adresindeki `favicon.ico`'ya düşüyordu.
- Çözüm:
  - Müzedeki Sivrihisar kiliminden (commons_168285603) "eli belinde" motifi kırpıldı. Kullanıcı kilim
    fotoğrafı istedi.
  - Aday motifler 16 ve 32 pikselde karşılaştırıldı. Kırmızı zemin üzerindeki beyaz figür en okunaklısıydı ve
    girişteki kadın dokuyucular anlatısıyla uyumlu.
  - Üretilen dosyalar: `favicon.ico` (16/32/48), `favicon-32.png`, `icon-192.png`, `apple-touch-icon.png`.
    Kaynak kırpma 175 px olduğu için 512 px'lik simge üretilmedi (bulanık olurdu).
- Ek: `og:*` ve `twitter:card` etiketleri. LinkedIn ve WhatsApp'ta paylaşılan bağlantı, müzenin "Hakkında"
  ekranını (1200×628) ve açıklamayı gösterir.
- Atıf: README Lisans bölümü ve `index.html` yorum satırı (Dosseman, CC BY-SA 4.0).

