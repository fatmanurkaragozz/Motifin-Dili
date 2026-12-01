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
