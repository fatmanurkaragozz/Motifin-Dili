---
title: Motifin Dili
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Kilim fotoğrafından motif ve kaynaklı yorum API'si
---

# Motifin Dili · kilimini yorumlat API'si

Anadolu kilimleri sanal müzesinin ("Motifin Dili", YMH463 Görüntü İşleme dönem projesi) fotoğraf yorumlama
sunucusu. Müze arayüzü GitHub Pages'te çalışır: __MUZE__

Kaynak kod: __REPO__

## Ne yapar
Yüklenen kilim fotoğrafını klasik görüntü işleme adımlarıyla işler: köşe önerisi, perspektif düzeltme,
alçak geçiren süzgeç, Lab renk uzayında K-ortalamalar ile renk azaltma, morfolojik temizlik, HOG ve k-NN ile
motif tanıma ve dijital yeniden çizim. Tanınan motifler için bilgi tabanındaki kaynaklı yorumları döndürür.
Derin öğrenme kullanılmaz.

## Gizlilik
- Hesap ve giriş yoktur, geçmiş tutulmaz.
- Fotoğraf yalnız analiz için geçici klasörde işlenir. En geç 15 dakika sonra, ya da kullanıcı "sil" deyince silinir.
- Erişim günlüğü kapalıdır.
- Yalnız müze sitesinden gelen tarayıcı çağrılarına izin verilir.

## Uç noktalar
| Yöntem | Yol | Görev |
|---|---|---|
| GET | `/api/saglik` | Sunucu hazır mı |
| POST | `/api/analiz` | Görsel yükle; köşe önerisi ve `analiz_id` döner |
| POST | `/api/analiz/{id}/tamamla` | Köşelerle tam işlem hattı; düzeltilmiş görsel, SVG, palet, motifler, anlatı |
| GET | `/api/analiz/{id}/dosya/{ad}` | Geçici sonuç dosyaları |
| DELETE | `/api/analiz/{id}` | Sonuçları hemen sil |

## Lisans
Kod MIT lisanslıdır. Bilgi tabanındaki motif yorumları belirtilen kaynaklardan alıntıdır.
