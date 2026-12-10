# Proje kuralları (unalbuyuksungur-site)

## Öncelik
1. V2'yi `unalbuyuksungur.com` kökünde canlıya almak.
2. Ardından Müzik Stüdyosu'nu sade biçimde (Shopier + form + e-posta) satışa açmak.

## Kapsam
- `studio_order_core/` **dondurulmuştur.** Sahibi açıkça istemedikçe değiştirilmez. Yeni güvenlik/sertleştirme fazı, yeni denetim turu veya yeni "üretim engeli" maddesi açılmaz.
- Her görev yalnızca komutta istenen kapsamı uygular. Kapsam dışı iyileştirmeler önerilebilir ama uygulanmaz.
- Push, `main` dalına işlem ve Cloudflare ayarı yalnızca komutta açıkça istenirse yapılır.

## Yayın düzeni
- **Canlı site:** `unalbuyuksungur.com` ← Cloudflare production dalı `release/v2-live`.
- **Önizleme:** `develop/v2-digital-world` ← `develop-v2-digital-world.unalbuyuksungur-v2.pages.dev`.
- Tüm geliştirmeler `develop/v2-digital-world` dalında yapılır ve önce önizlemeye push edilir.
- `release/v2-live` yalnızca sahip onayından sonra, komutta açıkça istendiğinde `git merge --ff-only develop/v2-digital-world` ile güncellenir.
- Cloudflare build komutu: `python3 v2/music/tools/build_publication.py --profile production --out _site`

## Stüdyo sipariş anahtarı
- Tek yer: `v2/music/tools/render_site.py` içindeki `STUDIO_ORDERS_OPEN` sabiti (varsayılan `False`). Build zamanında uygulanır.
- `False`: stüdyo sayfasında dört Shopier butonu "Çok yakında" (EN "Coming soon", DE "Demnächst") etiketli pasif butondur; üretilen HTML'de shopier.com geçmez, paket kartlarının üstünde "Siparişler çok yakında açılıyor" notu görünür, sayfadaki yasal metin bağlantıları gizlenir (`/yasal/...` sayfaları noindex olarak doğrudan adresle erişilebilir kalır).
- Siparişleri açmak için: sabiti `STUDIO_ORDERS_OPEN = True` yapın, `test_multilingual.py` içindeki `assertIs(render_site.STUDIO_ORDERS_OPEN, False)` satırını `True` olarak güncelleyin, testleri ve production build'i çalıştırıp `develop/v2-digital-world`'e push edin. Kaynak `v2/studio/index.html` her zaman açık hâli (Shopier bağlantıları) taşır.

## Video sipariş anahtarı
- Video sayfası: `v2/studio/video/index.html` → `/studio/video/` (EN/DE `/en/studio/video/`, `/de/studio/video/`).
- Tek yer: `v2/music/tools/render_site.py` içindeki `VIDEO_ORDERS_OPEN` sabiti (şu an `True`). `STUDIO_ORDERS_OPEN` ile aynı mantık, ondan bağımsızdır.
- `False`: video sayfasındaki üç Shopier butonu (`shopierSarkiVideo`, `shopierSarkiPlusVideo`, `shopierVideoKlip`) "Çok yakında" etiketli pasif butondur; üretilen HTML'de shopier.com geçmez, "Siparişler çok yakında açılıyor" notu eklenir, footer'daki yasal metin bağlantısı gizlenir.
- Değiştirirken `test_multilingual.py` içindeki `assertIs(render_site.VIDEO_ORDERS_OPEN, True)` satırını da güncelleyin; testler + production build çalıştırılıp `develop/v2-digital-world`'e push edilir. Kaynak sayfa her zaman açık hâli taşır.

## Yeni eser ekleme
- Her eser `v2/music/data/catalog.json` içinde `addedAt` (`"YYYY-MM-DD"`) taşır. Yeni eser eklenirken `addedAt`, eserin eklendiği gün olarak girilir; sonradan değiştirilmez.
- Bu tarih "En yeni" sıralamasını, 30 günlük "YENİ" rozetini ve ana sayfadaki yeni şarkı şeridini belirler (`v2/music/freshness.js`). `validate_catalog` eksik/geçersiz tarihte FAIL verir.

## Stüdyo yorumları
- Kaynak: `v2/studio/reviews.json` (JSON dizi). Boş dizi (`[]`) iken stüdyo sayfasında "Yorumlar" bölümü hiç üretilmez; ilk yorum eklenince build bölümü SSS'nin hemen önüne, üç dilde ekler. Dosya yalnız build girdisidir, ayrıca yayımlanmaz.
- Her yorum tam olarak şu alanları taşır: `name` (ad + soyadın baş harfi, ör. `"Ayşe K."`), `text` (müşterinin kendi sözleri, çevrilmez), `package` (ör. `"Özel Şarkı"`, `"Özel Şarkı Plus"`), `date` (`"YYYY-MM-DD"`), `promo` (`true` = tanıtım amaçlı ücretsiz/indirimli sipariş; "Tanıtım siparişi" / "Promotional order" / "Werbebestellung" rozeti görünür), `lang` (`"tr"`, `"en"` veya `"de"`; yorum metninin dili).
- Yalnız müşterinin yayın izni verdiği gerçek yorumlar eklenir; metin düzeltilmez. Biçim hatasında build durur (`[STUDIO-REVIEWS]`). Ekledikten sonra testler + production build çalıştırılıp `develop/v2-digital-world`'e push edilir.

## Raporlama ve test
- Raporlar Türkçe, komutta verilen RAPOR formatında yazılır.
- Testler gerçek riski kapsayacak kadar olmalı; aşırı büyük test dosyaları oluşturulmaz.
