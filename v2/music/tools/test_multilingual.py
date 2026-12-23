"""TR/EN/DE static routes, metadata, accessibility, fallback and shared catalog checks."""

import json
import html
import posixpath
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import render_site

ROOT = Path(__file__).resolve().parents[3]
CATALOG = json.loads((ROOT / "v2/music/data/catalog.json").read_text(encoding="utf-8"))
SOURCES = {p: (ROOT / p).read_bytes() for p in (
    "v2/index.html", "v2/music/index.html", "v2/music/work/index.html", "v2/studio/index.html",
    "v2/studio/video/index.html", "v2/privacy/index.html", "v2/podcast/index.html", "v2/podcast/data/podcasts.json", "v2/social/index.html", "v2/social/data/accounts.json", "v2/i18n/config.json", "v2/i18n/tr.json", "v2/i18n/en.json", "v2/i18n/de.json",
    render_site.REVIEWS, *render_site.TR_PAGES)}
# Görev 228: stüdyo Shopier ürünleri (external-links.js ile birebir; test_external_links denetler).
SHOPIER = {key: "https://www.shopier.com/unalbuyuksungur/" + num for key, num in (
    ("shopierOzelSarki", "52596551"), ("shopierOzelSarkiHaftaSonu", "52596592"),
    ("shopierOzelSarkiPlus", "52596612"), ("shopierOzelSarkiPlusHaftaSonu", "52596627"))}
# Görev 230: stüdyo meta açıklaması ve "Sorunuz mu var?" kutusunun Instagram butonu (dile göre).
STUDIO_COPY = {
    "tr": ("Hikâyenizden size özel şarkı. Özel Şarkı 690 TL, Özel Şarkı Plus 990 TL. Shopier ile güvenli ödeme, "
           "randevuyla üretim, randevudan itibaren en geç 48 saatte ilk teslim.", "Instagram'dan yaz"),
    "en": ("A custom song from your story. Özel Şarkı 690 TL, Özel Şarkı Plus 990 TL. Secure payment via Shopier, "
           "production by appointment, first delivery within 48 hours of your appointment.", "Message on Instagram"),
    "de": ("Ein persönlicher Song aus Ihrer Geschichte. Özel Şarkı 690 TL, Özel Şarkı Plus 990 TL. Sichere Zahlung über "
           "Shopier, Produktion nach Termin, erste Lieferung innerhalb von 48 Stunden nach Ihrem Termin.",
           "Auf Instagram schreiben"),
}


class MultilingualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = render_site.render(CATALOG, SOURCES)  # varsayılan: render_site.STUDIO_ORDERS_OPEN
        # Görev 232: siparişler açıkken stüdyo sayfası kaynakla aynı davranır (Shopier ve yasal bağlantılar).
        cls.open_pages = render_site.render(CATALOG, SOURCES, studio_orders_open=True)

    def test_key_parity_fallback_and_locale_constraints(self):
        config, messages = render_site.load_messages(SOURCES.__getitem__)
        self.assertEqual((config["locales"], config["default"]), (["tr", "en", "de"], "tr"))
        self.assertEqual(len({frozenset(m) for m in messages.values()}), 1)
        self.assertEqual(render_site.lookup({"tr": messages["tr"], "en": {}}, "en", "common.music"), "Müzik")
        broken = dict(SOURCES)
        broken["v2/i18n/en.json"] = b"{}"
        with self.assertRaisesRegex(render_site.LocaleError, "I18N-KEYS"):
            render_site.load_messages(broken.__getitem__)

    def test_static_locales_and_metadata(self):
        ids = {w["id"] for w in CATALOG["works"]}
        self.assertEqual(len(ids), 82)  # Görev 236: 68 + 10 "Yakında"
        # Turkish: 81 works + 4 rendered shells (Görev 220; privacy since Görev 231) + 4 Turkish-only pages
        # (Görev 221: blog, posts) + 5 draft legal pages (Görev 226); EN/DE: 81 works + 5 shells each.
        # Görev 240: + video sayfası (TR/EN/DE).
        self.assertEqual(len(self.pages), 278)  # Görev 252: +1 eser × 3 dil; 262: + sosyal medya
        for locale in ("en", "de"):
            home = self.pages[f"v2/{locale}/index.html"].decode("utf-8")
            catalog = self.pages[f"v2/{locale}/music/index.html"].decode("utf-8")
            studio = self.pages[f"v2/{locale}/studio/index.html"].decode("utf-8")
            privacy = self.pages[f"v2/{locale}/privacy/index.html"].decode("utf-8")
            for page, route in ((home, ""), (catalog, "music/"), (studio, "studio/"), (privacy, "privacy/")):
                with self.subTest(locale=locale, route=route):
                    self.assertIn(f'<html lang="{locale}">', page)
                    self.assertIn(f'<link rel="canonical" href="{render_site.locale_url(locale, route, "preview")}">', page)
                    self.assertIn(f'content="{ "en_US" if locale == "en" else "de_DE" }"', page)
                    self.assertEqual(page.count('rel="alternate" hreflang='), 4)  # tr, en, de, x-default
                    self.assertIn('X-Robots-Tag: noindex',
                                  __import__('build_publication').generated("preview", {})['_headers'])
                    self.assertEqual(page.count('class="language-switcher"'), 1)
                    self.assertEqual(page.count('aria-current="true"'), 1)
            self.assertIn("Digital Projects" if locale == "en" else "Digitale Projekte", home)
            self.assertEqual(home.count('<article class="project-card">'), 10)  # Görev 260: TRALVID üç ürün
            self.assertIn("A wall for ideas" if locale == "en" else "Pinnwand für Gedanken", home)
            self.assertIn('href="music/"', home)
            self.assertIn('href="../../music/catalog.css"', catalog)
            self.assertIn('src="../../music/catalog.js"', catalog)
            self.assertIn('href="../../studio/studio.css"', studio)
            self.assertIn('src="../../i18n/runtime.js"', studio)
            for work_id in ids:
                page = self.pages[f"v2/{locale}/music/work/{work_id}.html"].decode("utf-8")
                self.assertIn(f'<html lang="{locale}" data-work-id="{work_id}">', page)
                self.assertIn(f'<link rel="canonical" href="{render_site.locale_url(locale, "music/work/" + work_id, "preview")}">', page)
                self.assertEqual(page.count('rel="alternate" hreflang='), 4)
                self.assertIn('src="../../../music/work/work.js"', page)
                self.assertIn('src="../../../i18n/runtime.js"', page)

    def test_shell_seo_per_profile(self):
        """Görev 220: every TR/EN/DE shell gets canonical, hreflang (x-default = TR), OG and Twitter tags."""
        production = render_site.render(CATALOG, SOURCES, "production")
        for pages, origin in ((self.pages, "https://unalbuyuksungur-v2.pages.dev/"),
                              (production, "https://unalbuyuksungur.com/")):
            for locale in ("tr", "en", "de"):
                prefix = "" if locale == "tr" else locale + "/"
                for route in ("", "music/", "studio/"):
                    page = pages["v2/" + prefix + route + "index.html"].decode("utf-8")
                    with self.subTest(origin=origin, locale=locale, route=route):
                        self.assertIn(f'<link rel="canonical" href="{origin}{prefix}{route}">', page)
                        self.assertIn(f'<link rel="alternate" hreflang="x-default" href="{origin}{route}">', page)
                        self.assertIn(f'<meta property="og:url" content="{origin}{prefix}{route}">', page)
                        self.assertIn(f'<meta property="og:image" content="{origin}images/og/'
                                      'unal-digital-world-og-1200x630.jpg">', page)
                        for tag in ('property="og:title"', 'property="og:description"', 'name="twitter:card"',
                                    'name="twitter:title"', 'name="twitter:description"', 'name="twitter:image"'):
                            self.assertEqual(page.count(tag), 1, tag)
                        self.assertNotIn("/v2/", page)
        self.assertNotIn("pages.dev", "".join(p.decode("utf-8") for p in production.values()))
        with self.assertRaisesRegex(render_site.LocaleError, "I18N-PROFILE"):
            render_site.render(CATALOG, SOURCES, "staging")

    def test_studio_packages_and_inactive_ordering(self):
        """Siparişler AÇIK (studio_orders_open=True) iken stüdyo sayfası; kapalı durum ayrı testte."""
        messages = {locale: json.loads((ROOT / f"v2/i18n/{locale}.json").read_text(encoding="utf-8"))
                    for locale in ("tr", "en", "de")}
        for locale in ("tr", "en", "de"):
            prefix = "" if locale == "tr" else locale + "/"
            studio = (ROOT / "v2/studio/index.html").read_text(encoding="utf-8") if locale == "tr" else \
                self.open_pages[f"v2/{locale}/studio/index.html"].decode("utf-8")
            with self.subTest(locale=locale):
                self.assertIn(f'<html lang="{locale}">', studio)
                m = messages[locale]
                # Görev 227/228: iki paket kartı (adlar çevrilmez), fiyatlar ve statik HTML'de etkin Shopier bağlantıları.
                self.assertEqual(studio.count('<article class="studio-package"'), 2)
                for slug, name, price, keys, product in (
                        ("ozel-sarki", "ÖZEL ŞARKI", "690 TL", ("rev3", "alt8", "mp3"), "shopierOzelSarki"),
                        ("ozel-sarki-plus", "ÖZEL ŞARKI PLUS", "990 TL", ("rev5", "alt12", "wav"),
                         "shopierOzelSarkiPlus")):
                    card = studio.split(f'<h3 id="studio-{slug}">{name}</h3>', 1)[1].split("</article>", 1)[0]
                    self.assertIn(f'<p class="studio-price">{price}</p>', card)
                    for key in keys:
                        self.assertIn(f"<li>{html.escape(m['studio.pkg.' + key], quote=False)}</li>", card)
                    links = re.findall(r'<a class="studio-buy-[a-z]+" href="([^"]+)"[^>]*'
                                       r'data-purchase-link="(\w+)">([^<]+)</a>', card)
                    self.assertEqual(links, [(SHOPIER[product], product, m["studio.buy"]),
                                             (SHOPIER[product + "HaftaSonu"], product + "HaftaSonu",
                                              m["studio.buyWeekend"])])
                    self.assertEqual(card.count('target="_blank"'), 2)
                    self.assertEqual(card.count('rel="noopener noreferrer"'), 2)
                    self.assertEqual(card.count(f'aria-describedby="studio-{slug}"'), 2)
                    self.assertNotRegex(card, r"<button\b|disabled")  # Görev 228: pasif durum kalmadı
                weekend = studio.split('<aside class="studio-weekend"', 1)[1].split("</aside>", 1)[0]
                self.assertIn('<h3 id="studio-weekend">Hafta Sonu Teslim</h3>', weekend)
                self.assertIn(html.escape(m["studio.weekendText"], quote=False), weekend)
                self.assertRegex(m["studio.weekendText"], r"9[.:]00.*18[.:]00.*990 TL.*1[.,]390 TL")
                steps = studio.split('<ol class="studio-steps">', 1)[1].split("</ol>", 1)[0]
                self.assertEqual(re.findall(r"<li>(.*?)</li>", steps),
                                 [html.escape(m[f"studio.step{i}"], quote=False) for i in range(1, 6)])
                # Bookings randevu bağlantısı yalnız ödeme sonrası e-postayla gönderilir; sayfada yayınlanmaz.
                self.assertNotRegex(studio.lower(), r"bookings|outlook\.(office|live)|office365|calendly")
                # Görev 226: SSS en altta, footer'dan hemen önce; Görev 221 kısıtları SSS dışındaki tanıtım içindir.
                faq = studio.split('<section class="studio-section studio-faq"', 1)[1].split("</section>", 1)[0]
                self.assertRegex(studio.split(faq, 1)[1], r"^</section>\s*</main>\s*<footer")
                self.assertEqual(faq.count('<details class="faq-item">'), 18)
                self.assertIn(f'<h2 id="studio-faq">{messages[locale]["studio.faq"]}</h2>', faq)
                legal = "../yasal/" if locale == "tr" else "../../yasal/"
                self.assertIn(f'href="{legal}hizmet-kosullari/">{messages[locale]["footer.legal"]}</a>', studio)
                self.assertIn(f'href="{legal}iade/">{messages[locale]["studio.faq.a14b"]}</a>'
                              f'{html.escape(messages[locale]["studio.faq.a14c"], quote=False)}', faq)
                self.assertIn('href="../music/">', faq)
                # Görev 235: isim/açık rıza sorusu "İsimler doğru okunacak mı?" sorusundan hemen önce; KVKK #acik-riza.
                summaries = re.findall(r"<summary>(.*?)</summary>", faq)
                names = summaries.index(html.escape(messages[locale]["studio.faq.q07n"], quote=False))
                self.assertEqual(summaries[names + 1], html.escape(messages[locale]["studio.faq.q08"], quote=False))
                self.assertIn(f'href="{legal}kvkk/#acik-riza">{messages[locale]["studio.faq.a07nb"]}</a>', faq)
                if locale != "tr":
                    for key, value in messages["tr"].items():
                        if key.startswith("studio.faq") and value != messages[locale][key]:
                            self.assertNotIn(html.escape(value, quote=False), faq, key)
                rendered = self.open_pages["v2/" + ("" if locale == "tr" else locale + "/") + "studio/index.html"]
                self.assertEqual(rendered.count(b'"@type":"FAQPage"'), 1 if locale == "tr" else 0)  # yalnız TR
                if locale == "tr":
                    self.assertEqual(rendered.count(b'"@type":"Question"'), 18)
                studio = studio.replace(faq, "")
                text = " ".join(html.unescape(studio).split())
                for key in ("studio.status", "studio.service.song", "studio.service.video", "studio.priceNote",
                            "studio.inc1", "studio.inc2", "studio.inc3", "studio.exc1", "studio.exc2", "studio.exc3",
                            "studio.usageText", "studio.notify", "studio.notifyText", "studio.notifyText2",
                            "studio.notifyCta"):
                    self.assertIn(m[key], text, key)
                # Görev 229: iletişim kutusu (mailto + Instagram anahtarı). Görev 232: açılış öncesi ifadeler
                # yalnız siparişler açıkken yoktur (kapalı durum: test_studio_orders_switch).
                self.assertIn(f'<a href="mailto:destek@unalbuyuksungur.com">destek@unalbuyuksungur.com</a>', studio)
                rendered_text = rendered.decode("utf-8").lower()
                self.assertNotRegex(rendered_text, r"çok yakında|sipariş açılışından|very soon|when orders open"
                                                   r"|sehr bald|besteller")
                # Görev 230: meta açıklamada 48 saatin randevudan itibaren olduğu ve iletişim butonu metni.
                meta, cta = STUDIO_COPY[locale]
                self.assertEqual(m["studio.meta"], meta)
                for attr in ('name="description"', 'property="og:description"', 'name="twitter:description"'):
                    self.assertIn(f'<meta {attr} content="{html.escape(meta, quote=True)}">',
                                  rendered.decode("utf-8"), attr)
                notify = html.unescape(studio.split('<section class="studio-notify"', 1)[1].split("</section>", 1)[0])
                self.assertRegex(notify, r'<a class="studio-notify-link" data-external-link="instagram"\s+'
                                         rf'data-external-label="{re.escape(cta)}">{re.escape(cta)}</a>')
                # Görev 227: eski START/PLUS/PREMIUM ve "MP3 teslim (mümkünse WAV)" kalktı; form, ödeme sayfası,
                # e-posta alanı veya iframe yok. Görev 228: sayfadaki Shopier adresleri yalnız dört ürün bağlantısı.
                self.assertNotRegex(text, r"\bSTART\b|\bPREMIUM\b|mümkünse WAV|WAV where possible|acil tarife")
                self.assertNotRegex(studio.lower(), r'<form\b|checkout|type="email"|<iframe\b')
                self.assertEqual(sorted(re.findall(r"https://www\.shopier\.com/[^\"\s<]*", studio)),
                                 sorted(SHOPIER.values()))
                # Görev 228: SSS kaynakla senkron (çalışma saati ve hafta sonu teslimi, fiyatlar).
                for key in ("studio.faq.a02", "studio.faq.a03"):
                    self.assertIn(html.escape(m[key], quote=False), faq, key)
                self.assertIn("6 çalışma saati" if locale == "tr" else
                              {"en": "6 working hours", "de": "6 Arbeitsstunden"}[locale], m["studio.faq.a02"])
                self.assertEqual(studio.count('aria-current="page"'), 1)
                self.assertIn('href="../music/"', studio)
                self.assertIn('href="./" aria-current="page"', studio)

    def test_studio_orders_switch(self):
        """Görev 232: anahtar kapalıyken "Çok yakında" var, shopier.com ve yasal bağlantı yok; açıkken tersi."""
        self.assertIs(render_site.STUDIO_ORDERS_OPEN, True)  # Görev 235: satış açıldı
        closed = render_site.render(CATALOG, SOURCES, studio_orders_open=False)
        soon = {"tr": ("Çok yakında", "Siparişler çok yakında açılıyor. Sorularınız için"),
                "en": ("Coming soon", "Orders are opening soon. For questions, write to"),
                "de": ("Demnächst", "Bestellungen sind in Kürze möglich. Bei Fragen schreiben Sie an")}
        for locale, (label, note) in soon.items():
            rel = "v2/" + ("" if locale == "tr" else locale + "/") + "studio/index.html"
            with self.subTest(locale=locale):
                page, opened = closed[rel].decode("utf-8"), self.open_pages[rel].decode("utf-8")
                self.assertEqual(opened, self.pages[rel].decode("utf-8"))  # varsayılan build = açık (Görev 235)
                # Kapalı: dört pasif buton, not, shopier.com ve yasal bağlantı yok; fiyat/SSS/iletişim kutusu yerinde.
                self.assertNotIn("shopier.com", page)
                self.assertNotIn("data-purchase-link", page)
                self.assertNotIn("yasal/", page)
                buttons = re.findall(r'<span class="studio-buy-(button|weekend) is-soon" role="link" '
                                     r'aria-disabled="true" aria-describedby="studio-ozel-sarki(?:-plus)?">([^<]+)</span>',
                                     page)
                self.assertEqual([b[1] for b in buttons], [label, "Hafta Sonu Teslim · " + label] * 2)
                self.assertEqual(page.count(label), 4)
                self.assertIn(f'<p class="studio-soon-note" role="note">{note} '
                              '<a href="mailto:destek@unalbuyuksungur.com">destek@unalbuyuksungur.com</a></p>\r\n'
                              '            <div class="studio-grid">', page)
                for fixed in ('<p class="studio-price">690 TL</p>', '<p class="studio-price">990 TL</p>',
                              '<ol class="studio-steps">', '<section class="studio-notify"', 'class="faq-item"'):
                    self.assertIn(fixed, page)
                self.assertEqual(page.count('<details class="faq-item">'), 18)
                # Açık: bugünkü davranış — Shopier ve yasal bağlantılar var, "Çok yakında" ve not yok.
                self.assertEqual(len(re.findall(r'href="https://www\.shopier\.com/', opened)), 4)
                self.assertEqual(len(re.findall(r'href="[^"]*yasal/', opened)), 4)
                self.assertNotIn(label, opened)
                self.assertNotIn("studio-soon-note", opened)
                self.assertNotIn("is-soon", opened)

    def test_video_page(self):
        """Görev 240: studio/video/ 3 dilde; bölüm sırası, 4 örnek klip, 3 Shopier ürünü, SSS + FAQPage, SEO."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        for locale in ("tr", "en", "de"):
            prefix = "" if locale == "tr" else locale + "/"
            page = self.pages[f"v2/{prefix}studio/video/index.html"].decode("utf-8")
            m = messages[locale]
            with self.subTest(locale=locale):
                self.assertIn(f'<html lang="{locale}">', page)
                self.assertIn(f'<link rel="canonical" href="{render_site.locale_url(locale, "studio/video/", "preview")}">', page)
                self.assertEqual(page.count('rel="alternate" hreflang='), 4)
                description = re.search(r'<meta name="description" content="([^"]*)">', page)[1]
                self.assertEqual(html.unescape(description), m["video.meta"])
                order = [page.index(f'id="{i}"') for i in ("video-title", "video-process", "video-samples",
                                                          "paketler", "video-important", "video-faq", "video-notify")]
                self.assertEqual(order, sorted(order))
                self.assertIn(f'<h1 id="video-title">{html.escape(m["video.h1"], quote=False)}</h1>', page)
                self.assertEqual(page.count("<li>", page.index('<ol class="studio-steps">'),
                                            page.index("</ol>")), 5)
                samples = page.split('aria-labelledby="video-samples">', 1)[1].split("</section>", 1)[0]
                self.assertEqual(re.findall(r'<h3 class="sample-title"><a href="\.\./\.\./music/work/(w-\d{4})\.html">',
                                            samples), ["w-0044", "w-0018", "w-0038", "w-0060"])
                self.assertEqual(len(re.findall(r'<button class="sample-play" type="button" data-video-id="[\w-]{11}"',
                                                samples)), 4)
                self.assertIn('href="../../music/?koleksiyon=burc-serisi"', samples)
                self.assertEqual(len(re.findall(r'<img src="(\.\./)+music/images/c-\d{4}-400\.webp\?v=[0-9a-f]{12}"', samples)), 4)
                self.assertEqual(re.findall(r'href="(https://www\.shopier\.com/[^"]+)"', page),
                                 ["https://www.shopier.com/unalbuyuksungur/" + n for n in ("52905449", "52905472", "52905482")])
                self.assertEqual(re.findall(r'<p class="studio-price">([^<]+)</p>', page), ["1.590 TL", "1.890 TL", "1.290 TL"])
                self.assertEqual(page.count('<details class="faq-item">'), 8)
                self.assertEqual(page.count('"@type":"FAQPage"'), 1)
                self.assertEqual(page.count('"@type":"Question"'), 8)
                self.assertIn(json.dumps(m["video.faq.q1"], ensure_ascii=False), page)
                self.assertIn(html.escape(m["video.importantText"], quote=False), page)
                self.assertEqual(len(re.findall(r'href="[^"]*yasal/hizmet-kosullari/"', page)), 1)
                self.assertNotRegex(page, r"aria-disabled|is-soon|studio-soon-note")
        studio = self.pages["v2/studio/index.html"].decode("utf-8")
        self.assertIn('<a href="video/#paketler">Şarkınıza klip de ister misiniz? Şarkı + Video paketlerine göz atın →</a>',
                      studio)
        self.assertNotIn("(yakında)", studio)
        self.assertIs(render_site.VIDEO_ORDERS_OPEN, True)

    def test_video_orders_switch(self):
        """Görev 240: VIDEO_ORDERS_OPEN=False iken video sayfasında shopier.com ve yasal bağlantı yok, "Çok yakında" var."""
        closed = render_site.render(CATALOG, SOURCES, video_orders_open=False)
        for locale, label in (("tr", "Çok yakında"), ("en", "Coming soon"), ("de", "Demnächst")):
            prefix = "" if locale == "tr" else locale + "/"
            page = closed[f"v2/{prefix}studio/video/index.html"].decode("utf-8")
            with self.subTest(locale=locale):
                self.assertNotIn("shopier.com", page)
                self.assertNotIn("data-purchase-link", page)
                self.assertNotIn("yasal/", page)
                self.assertEqual(len(re.findall(r'<span class="studio-buy-button is-soon" role="link" aria-disabled="true" '
                                                r'aria-describedby="video-[\w-]+">' + label + "</span>", page)), 3)
                self.assertIn('class="studio-soon-note"', page)
                # stüdyo (şarkı) sayfası bu anahtardan etkilenmez
                self.assertEqual(closed[f"v2/{prefix}studio/index.html"], self.pages[f"v2/{prefix}studio/index.html"])

    def test_privacy_youtube_note_covers_studio(self):
        """Görev 240: gizlilikteki YouTube cümlesi stüdyo sayfalarını da kapsar."""
        notes = {"tr": "Eser, Podcast ve Müzik Stüdyosu sayfalarında YouTube videoları",
                 "en": "On the work, Podcast and Music Studio pages, YouTube videos",
                 "de": "Auf den Werkseiten, der Podcast-Seite und den Seiten des Musikstudios werden YouTube-Videos"}
        for locale, note in notes.items():
            page = self.pages[f"v2/{'' if locale == 'tr' else locale + '/'}privacy/index.html"].decode("utf-8")
            self.assertIn(note, " ".join(html.unescape(page).split()), locale)
            self.assertIn("youtube-nocookie.com", page)

    def test_privacy_youtube_player_load_cookies_and_policy_link(self):
        """Görev 258: tıklamadan yüklenmez; tıklanınca YouTube'a bağlanılır; çerez kullanabilir; politika bağlantısı."""
        meanings = {
            "tr": ("basana kadar yüklenmez.", "oynatıcısı (youtube-nocookie.com) yüklenir ve YouTube'a bağlantı kurulur",
                   "YouTube kendi çerezlerini veya benzeri teknolojileri kullanabilir", "YouTube'un gizlilik politikası",
                   "Site çerez kullanmaz.", "Cloudflare Web Analytics kullanılır."),
            "en": ("do not load until you press play.", "is loaded and a connection to YouTube is made",
                   "YouTube may use its own cookies or similar technologies", "YouTube's privacy policy",
                   "The site does not use cookies.", "Cloudflare Web Analytics is used"),
            "de": ("erst geladen, wenn Sie auf Abspielen drücken.", "geladen und eine Verbindung zu YouTube hergestellt",
                   "kann YouTube eigene Cookies oder ähnliche Technologien verwenden",
                   "die Datenschutzerklärung von YouTube", "Die Website verwendet keine Cookies.",
                   "Cloudflare Web Analytics eingesetzt")}
        for locale, sentences in meanings.items():
            page = self.pages[f"v2/{'' if locale == 'tr' else locale + '/'}privacy/index.html"].decode("utf-8")
            text = " ".join(html.unescape(page).split())
            for sentence in sentences[:3] + sentences[4:]:
                self.assertIn(sentence, text, locale)
            self.assertIn('<a href="https://policies.google.com/privacy" target="_blank" rel="noopener">'
                          f'{sentences[3]}</a>', html.unescape(page), locale)

    def test_cover_urls_are_content_versioned(self):
        """Görev 241: build'in ürettiği bütün HTML'deki kapak adresleri ?v=<sha256[:12]> taşır (catalog.js, work.js
        imageUrl() ve og:image ile aynı kural); sürüm görsel içeriğine bağlıdır."""
        digests = {i["path"]: i["sha256"] for c in CATALOG["covers"] for i in c["webImages"]}
        found = 0
        for rel, data in self.pages.items():
            for path, version in re.findall(r'music/(images/c-\d{4}-\d+\.webp)(\?v=[0-9a-f]+)?', data.decode("utf-8")):
                with self.subTest(rel=rel, path=path):
                    self.assertEqual(version, "?v=" + digests[path][:12])
                found += 1
        self.assertGreater(found, 0)
        for script in ("v2/music/catalog.js", "v2/music/work/work.js"):
            self.assertIn('return ASSET_ROOT + image.path + "?v=" + image.sha256.slice(0, 12);',
                          (ROOT / script).read_text(encoding="utf-8"), script)
        # Görev 241: yenilenen Anneler Günü kapağı (c-0004) yeni sürümüyle görünür; değişmeyen kapaklar aynı kalır.
        cover = next(c for c in CATALOG["covers"] if c["id"] == "c-0004")
        self.assertEqual(cover["sha256"], "84dfd9a47b7e929d77d75aaeb8834b530f68a15e22802364538e6d8bf62cec85")
        self.assertEqual(render_site.cover_url("../", cover["webImages"][0]),
                         "../music/images/c-0004-400.webp?v=" + cover["webImages"][0]["sha256"][:12])
        changed = json.loads(json.dumps(CATALOG))
        changed["covers"][0]["webImages"][0]["sha256"] = "0" * 64
        self.assertEqual(render_site.cover_url("", changed["covers"][0]["webImages"][0])[-15:], "?v=000000000000")
        self.assertEqual(render_site.cover_url("", CATALOG["covers"][1]["webImages"][0]),
                         render_site.cover_url("", changed["covers"][1]["webImages"][0]))  # değişmeyen aynı
        with self.assertRaisesRegex(render_site.LocaleError, "COVER-VERSION"):
            render_site.cover_url("", {"path": "images/c-0001-400.webp", "sha256": None})

    def test_legal_pages_final(self):
        """Görev 235: yasal metinler yürürlükte — taslak notu/yer tutucu yok, yürürlük tarihi var, noindex sürer."""
        for slug in render_site.LEGAL_PAGES:
            page = self.pages[f"v2/yasal/{slug}/index.html"].decode("utf-8")
            with self.subTest(slug=slug):
                self.assertNotRegex(page, r"(?i)taslak|\[[A-ZÇĞİÖŞÜ ]{3,}|hukukçu|önemli notlar|onay kutuları")
                self.assertRegex(page, r'<p class="legal-effective">Yürürlük tarihi: \d{1,2} \w+ 20\d\d</p>')
                self.assertIn('<meta name="robots" content="noindex, follow">', page)
                self.assertIn('<p class="legal-effective">Yürürlük tarihi: 13 Kasım 2026</p>', page)  # Görev 240
        # Görev 240: video klip maddeleri (kaynak: yasal-metinler.md, 13 Kasım 2026 sürümü).
        legal = {slug: self.pages[f"v2/yasal/{slug}/index.html"].decode("utf-8") for slug in render_site.LEGAL_PAGES}
        self.assertIn("<h2>Madde 4/A – Video klip</h2>", legal["mesafeli-satis"])
        self.assertIn("<p>9.7. Video klip", legal["mesafeli-satis"])
        self.assertIn("<h2>Video klip paketleri</h2>", legal["on-bilgilendirme"])
        self.assertIn("<td>Video klip teslim edildi, alıcı beğenmedi</td>", legal["iade"])
        self.assertIn("<td>Klip tarifi</td>", legal["kvkk"])
        self.assertIn("Google (Flow)", legal["kvkk"])
        kvkk = self.pages["v2/yasal/kvkk/index.html"].decode("utf-8")
        self.assertEqual(kvkk.count('<h2 id="acik-riza">Yurt Dışına Aktarım Açık Rıza Metni</h2>'), 1)
        self.assertLess(kvkk.index('id="acik-riza"'), kvkk.index('<nav class="legal-links"'))

    def test_coming_soon_songs(self):
        """Görev 236: bağlantısı ve videosu olmayan kayıt "Yakında yayında" rozeti alır (kural catalog.json'dan);
        Görev 249'dan beri böyle kayıt yok."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        self.assertEqual({loc: messages[loc]["music.comingSoon"] for loc in ("tr", "en", "de")},
                         {"tr": "Yakında yayında", "en": "Coming soon", "de": "Bald verfügbar"})
        self.assertEqual({loc: messages[loc]["music.lang.en"] for loc in ("tr", "en", "de")},
                         {"tr": "İngilizce", "en": "English", "de": "Englisch"})
        soon = [r["id"] for r in CATALOG["recordings"] if "videos" not in r
                and not any(v for k, v in r["links"].items() if k != "other") and not r["links"]["other"]]
        self.assertEqual(soon, [])  # Görev 249: 13 eserin videosu yayımlandı
        self.assertEqual([w["id"] for w in CATALOG["works"] if w["language"] == "en"], ["w-0076", "w-0081"])  # Rise and Shine, Next Point TR (English)
        for rel in ("v2/music/catalog.js", "v2/music/work/work.js"):
            js = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("function isComingSoon(recording)", js, rel)
            self.assertIn('tr("music.comingSoon", "Yakında yayında")', js, rel)
            self.assertIn('en: "İngilizce"', js, rel)
        self.assertIn('<p class="work-soon" id="work-soon" hidden></p>',
                      (ROOT / "v2/music/work/index.html").read_text(encoding="utf-8"))
        page = self.pages["v2/en/music/work/w-0076.html"].decode("utf-8")
        self.assertIn("Rise and Shine is an English work by Ünal Büyüksungur. Explore its original lyrics, story and music video.", page)
        self.assertIn("Bu Oda ist ein türkisches Werk von Ünal Büyüksungur. Originaltext, Geschichte und Musikvideo entdecken.",
                      self.pages["v2/de/music/work/w-0072.html"].decode("utf-8"))

    def test_gorev_246_new_works_lyrics_and_stories(self):
        """Görev 246: Gıybet + Next Point TR (Deutsch/English) üç dilde üretilir; 13 eserde söz ve hikâye dolu."""
        works = {w["id"]: w for w in CATALOG["works"]}
        self.assertEqual([(works[w]["title"], works[w]["slug"], works[w]["language"], works[w]["releaseStatus"]) for w in ("w-0079", "w-0080", "w-0081")],
                         [("Gıybet", "giybet", "tr", "unknown"), ("Next Point TR (Deutsch)", "next-point-tr-deutsch", "de", "unknown"),
                          ("Next Point TR (English)", "next-point-tr-english", "en", "unknown")])
        for wid in ("w-0079", "w-0080", "w-0081"):
            for prefix in ("v2/music/work/", "v2/en/music/work/", "v2/de/music/work/"):
                self.assertIn(f"{prefix}{wid}.html", self.pages)
        for wid in [f"w-{n:04d}" for n in range(69, 82)]:
            for field, folder in (("lyrics", "lyrics"), ("story", "stories")):
                self.assertEqual(works[wid][field], {"status": "published", "file": f"content/{folder}/{wid}.txt"}, wid)
                text = (ROOT / f"v2/music/content/{folder}/{wid}.txt").read_text(encoding="utf-8")
                self.assertTrue(text.strip() and not text.startswith(("Hikayesi", "Story", "Geschichte")), wid)
        relations = {frozenset((r["source"], r["target"])) for r in CATALOG["relations"] if r["type"] == "adaptation"}
        self.assertLessEqual({frozenset(("w-0075", "w-0080")), frozenset(("w-0075", "w-0081"))}, relations)

    def test_privacy_mentions_new_song_bar_preference(self):
        """Görev 254: gizlilik sayfası üç dilde duyuru şeridini kapatma tercihinden söz eder."""
        for path, sentence in (("v2/privacy/index.html", "Ana sayfadaki yeni şarkı duyurusunu kapatırsanız, bu tercih yalnızca tarayıcınızda saklanır; sunucumuza gönderilmez ve sizi tanımlamak için kullanılmaz."),
                               ("v2/en/privacy/index.html", "If you close the new-song announcement on the home page, this choice is stored only in your browser; it is not sent to our server and is not used to identify you."),
                               ("v2/de/privacy/index.html", "Wenn Sie die Hinweisleiste zu neuen Songs auf der Startseite schließen, wird diese Auswahl nur in Ihrem Browser gespeichert; sie wird nicht an unseren Server gesendet und nicht zu Ihrer Identifizierung verwendet.")):
            self.assertIn(sentence, self.pages[path].decode("utf-8"), path)

    def test_gorev_252_telve(self):
        """Görev 252: Telve üç dilde üretilir; videolu, söz ve hikâye dolu, "Yakında" rozeti kuralına girmez."""
        work = next(w for w in CATALOG["works"] if w["id"] == "w-0082")
        recording = next(r for r in CATALOG["recordings"] if r["workId"] == "w-0082")
        self.assertEqual((work["title"], work["slug"], work["language"], work["releaseStatus"]), ("Telve", "telve", "tr", "unknown"))
        self.assertEqual([v["videoId"] for v in recording["videos"]], ["Ae3IyHSuUNk"])
        for field in ("lyrics", "story"):
            self.assertEqual(work[field]["status"], "published")
            self.assertTrue((ROOT / "v2/music" / work[field]["file"]).read_text(encoding="utf-8").strip())
        for prefix, phrase in (("", "video klibi"), ("en/", "music video"), ("de/", "Musikvideo")):
            page = self.pages[f"v2/{prefix}music/work/w-0082.html"].decode("utf-8")
            self.assertIn(phrase, re.search(r'<meta name="description" content="([^"]*)"', page).group(1), prefix)

    def test_meta_description_mentions_video_only_with_video(self):
        """Görev 247: eser açıklamasında video ifadesi videosu olan eserde (Görev 249'dan beri 13 yeni eser dahil)."""
        with_video = next(r["workId"] for r in CATALOG["recordings"] if r.get("videos"))
        self.assertIn("Explore its original lyrics, story and music video.",
                      self.pages[f"v2/en/music/work/{with_video}.html"].decode("utf-8"))
        self.assertIn("Originaltext, Geschichte und Musikvideo entdecken.",
                      self.pages[f"v2/de/music/work/{with_video}.html"].decode("utf-8"))
        for wid in [f"w-{n:04d}" for n in range(69, 82)]:
            for locale, phrase in (("en", "music video"), ("de", "Musikvideo")):
                page = self.pages[f"v2/{locale}/music/work/{wid}.html"].decode("utf-8")
                desc = re.search(r'<meta name="description" content="([^"]*)"', page).group(1)
                self.assertIn(phrase, desc, (wid, locale))
            page = self.pages[f"v2/music/work/{wid}.html"].decode("utf-8")
            self.assertIn("video klibi", re.search(r'<meta name="description" content="([^"]*)"', page).group(1), wid)
        # Videosuz ve boş durumlar katalogda kalmadı; kurallar kopya katalogla denenir.
        import copy
        empty = copy.deepcopy(CATALOG)
        del next(r for r in empty["recordings"] if r["workId"] == "w-0079")["videos"]
        pages = render_site.render(empty, SOURCES)  # videosuz → "video" yok
        self.assertIn("Explore its original lyrics and story.", pages["v2/en/music/work/w-0079.html"].decode("utf-8"))
        # Söz/hikâye/video hiçbiri yoksa: "Yakında".
        work = next(w for w in empty["works"] if w["id"] == "w-0079")
        work["lyrics"], work["story"] = {"status": "missing", "file": None}, {"status": "missing", "file": None}
        pages = render_site.render(empty, SOURCES)
        self.assertIn("Gıybet is a Turkish work by Ünal Büyüksungur. Coming soon.", pages["v2/en/music/work/w-0079.html"].decode("utf-8"))
        self.assertIn("Gıybet ist ein türkisches Werk von Ünal Büyüksungur. Bald verfügbar.", pages["v2/de/music/work/w-0079.html"].decode("utf-8"))

    def test_german_english_collection(self):
        """Görev 238: "Almanca ve İngilizce Şarkılar" (slug aynı), 4 eser; EN/DE adları i18n'den, TR katalogdan."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        collection = next(c for c in CATALOG["collections"] if c["slug"] == "almanca-sarkilar")
        self.assertEqual([m["workId"] for m in collection["members"]], ["w-0026", "w-0058", "w-0037", "w-0076", "w-0080", "w-0081"])  # Görev 246: 4 → 6 eser
        self.assertEqual((collection["title"], collection["description"]),
                         ("Almanca ve İngilizce Şarkılar", "Almanca ve İngilizce seslendirilen eserler."))
        key = "music.collection.almanca-sarkilar."
        self.assertEqual({loc: (messages[loc][key + "title"], messages[loc][key + "description"]) for loc in messages},
                         {"tr": (collection["title"], collection["description"]),
                          "en": ("German & English Songs", "Works performed in German and English."),
                          "de": ("Deutsche & englische Songs", "Auf Deutsch und Englisch gesungene Werke.")})
        for rel in ("v2/music/catalog.js", "v2/music/work/work.js"):
            self.assertIn('tr("music.collection." + collection.slug + ".title", collection.title)',
                          (ROOT / rel).read_text(encoding="utf-8"), rel)

    def test_every_collection_has_translations(self):
        """Görev 239: üç koleksiyonun adı ve açıklaması EN/DE'de çevrili; TR anahtarı katalogla aynı."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        expected = {"burc-serisi": ("12 Zodiac Signs", "12 Sternzeichen"),
                    "ozel-gun-sarkilari": ("Special Occasion Songs", "Lieder für besondere Anlässe"),
                    "almanca-sarkilar": ("German & English Songs", "Deutsche & englische Songs")}
        self.assertEqual({c["slug"] for c in CATALOG["collections"]}, set(expected))
        for collection in CATALOG["collections"]:
            key = "music.collection." + collection["slug"] + "."
            self.assertEqual((messages["tr"][key + "title"], messages["tr"][key + "description"]),
                             (collection["title"], collection["description"]))
            self.assertEqual((messages["en"][key + "title"], messages["de"][key + "title"]), expected[collection["slug"]])
            self.assertNotEqual(messages["en"][key + "description"], collection["description"])

    def test_studio_samples(self):
        """Görev 239: "Örnek dinle" Nasıl çalışır ile Paketler arasında; 4 eser, tıkla-yükle video, eser ve koleksiyon bağlantıları."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        ids = ["w-0021", "w-0046", "w-0044", "w-0018"]  # Bugün Benim Doğum Günüm, Mutlu Yıllar, Koç, Boğa
        for locale in ("tr", "en", "de"):
            page = self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "studio/index.html"].decode("utf-8")
            with self.subTest(locale=locale):
                self.assertLess(page.index('id="studio-process"'), page.index('id="studio-samples"'))
                self.assertLess(page.index('id="studio-samples"'), page.index('id="studio-packages"'))
                section = page.split('aria-labelledby="studio-samples">', 1)[1].split("</section>", 1)[0]
                self.assertIn(f'<h2 id="studio-samples">{messages[locale]["studio.samples"]}</h2>', section)
                self.assertEqual(re.findall(r'<h3 class="sample-title"><a href="\.\./music/work/(w-\d{4})\.html">', section), ids)
                self.assertEqual(len(re.findall(r'<button class="sample-play" type="button" data-video-id="[\w-]{11}"', section)), 4)
                self.assertEqual(section.count("https://www.youtube.com/watch?v="), 4)
                self.assertNotIn("youtube-nocookie", section)  # oynatıcı yalnız tıklayınca (sayfa betiği)
                self.assertIn('href="../music/?koleksiyon=burc-serisi"', section)
                self.assertIn('href="../music/?koleksiyon=ozel-gun-sarkilari"', section)
                self.assertEqual(len(re.findall(r'<img src="(\.\./)+music/images/c-\d{4}-400\.webp\?v=[0-9a-f]{12}"[^>]* alt="[^"]+"', section)), 4)
        with self.assertRaises(render_site.LocaleError):
            render_site.studio_samples("<!-- STUDIO_SAMPLES -->", {**CATALOG, "collections": []}, "tr",
                                       render_site.load_messages(SOURCES.__getitem__)[1])

    def test_studio_reviews_only_when_present(self):
        """Görev 239: reviews.json boşken "Yorumlar" bölümü hiç yok; örnek veriyle bölüm ve tanıtım rozeti var."""
        self.assertEqual(json.loads(SOURCES[render_site.REVIEWS]), [])
        for locale in ("tr", "en", "de"):
            page = self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "studio/index.html"].decode("utf-8")
            self.assertNotIn("studio-reviews", page)
            self.assertNotIn("STUDIO_REVIEWS", page)
        sample = [{"name": "Ayşe K.", "text": "Çok güzel <oldu>!", "package": "Özel Şarkı", "date": "2026-11-01",
                   "promo": True, "lang": "tr"},
                  {"name": "John D.", "text": "Lovely song.", "package": "Özel Şarkı Plus", "date": "2026-11-02",
                   "promo": False, "lang": "en"}]
        pages = render_site.render(CATALOG, {**SOURCES, render_site.REVIEWS: json.dumps(sample).encode("utf-8")})
        badges = {"tr": "Tanıtım siparişi", "en": "Promotional order", "de": "Werbebestellung"}
        for locale, badge in badges.items():
            page = pages["v2/" + ("" if locale == "tr" else locale + "/") + "studio/index.html"].decode("utf-8")
            with self.subTest(locale=locale):
                section = page.split('<section class="studio-section studio-reviews"', 1)[1].split("</section>", 1)[0]
                self.assertLess(page.index("studio-reviews"), page.index('id="studio-faq"'))
                self.assertEqual(section.count('<li class="review">'), 2)
                self.assertEqual(section.count(f'<span class="review-badge">{badge}</span>'), 1)
                self.assertIn("Çok güzel &lt;oldu&gt;!", section)
                self.assertIn('<time datetime="2026-11-01">01.11.2026</time>', section)
        for bad in ({**sample[0], "name": "Ayşe Kaya"}, {**sample[0], "promo": "yes"}, {**sample[0], "lang": "fr"}):
            with self.assertRaises(render_site.LocaleError):
                render_site.load_reviews(json.dumps([bad]).encode("utf-8"))

    def test_site_footer_contact_and_alt_texts(self):
        """Görev 239: kaynak sayfaların (Görev 240: + video; 255: + podcast, 16) footer'ında destek e-postası ve Instagram; içerik görsellerinde alt metin."""
        sources = [rel for rel in subprocess.run(["git", "ls-files", "v2/*.html"], cwd=ROOT, capture_output=True,
                                                 text=True).stdout.split() if "site-footer" in (ROOT / rel).read_text(encoding="utf-8")]
        self.assertEqual(len(sources), 17)  # Görev 255: + podcast; 262: + sosyal medya
        for rel in sources:
            footer = (ROOT / rel).read_text(encoding="utf-8").split('<footer class="site-footer">', 1)[1].split("</footer>", 1)[0]
            self.assertIn('href="mailto:destek@unalbuyuksungur.com">destek@unalbuyuksungur.com</a>', footer, rel)
            self.assertIn('data-external-link="instagram" data-external-label="Instagram profilini aç">Instagram</a>', footer, rel)
            self.assertIn(">Gizlilik</a>", footer, rel)
            self.assertNotRegex((ROOT / rel).read_text(encoding="utf-8"), r'<img\b[^>]*\balt=""', rel)
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        for locale in ("en", "de"):
            home = self.pages[f"v2/{locale}/index.html"].decode("utf-8")
            for key in ("home.hero.alt", "blog.alt.ai", "blog.alt.tourism", "blog.alt.neYapayim"):
                self.assertIn(f'alt="{html.escape(messages[locale][key], quote=True)}"', home)
            self.assertIn(f'data-external-label="{messages[locale]["common.instagram"]}">Instagram</a>', home)

    def test_home_music_showcase(self):
        """Görev 224: Müzik vitrini statik HTML; sayılar katalogdan, kartlar FEATURED_WORKS listesinden (eser kimliği)."""
        self.assertEqual(render_site.FEATURED_WORKS, ("w-0023", "w-0013", "w-0014", "w-0016"))
        titles = {w["id"]: w["title"] for w in CATALOG["works"]}
        expected = {"works": len(CATALOG["works"]), "recordings": len(CATALOG["recordings"]),
                    "collections": len(CATALOG["collections"])}
        for locale, prefix in (("tr", ""), ("en", "../"), ("de", "../")):
            page = self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "index.html"].decode("utf-8")
            section = page.split('<section class="music-showcase" id="muzik"', 1)[1].split("</section>", 1)[0]
            with self.subTest(locale=locale):
                for key, value in expected.items():
                    self.assertIn(f'<dd data-home-stat="{key}">{value}</dd>', section)
                cards = re.findall(r'<a class="featured-work" href="music/work/(w-\d{4})\.html"><img src="([^"]+)"'
                                   r' srcset="([^"]+)"[^>]* loading="lazy"[^>]*><span>([^<]+)</span>', section)
                self.assertEqual([c[0] for c in cards], list(render_site.FEATURED_WORKS))
                for work_id, src, srcset, title in cards:
                    self.assertEqual(html.unescape(title), titles[work_id])
                    self.assertRegex(src, "^" + re.escape(prefix) + r"music/images/c-\d{4}-400\.webp\?v=[0-9a-f]{12}$")
                    self.assertRegex(srcset, r"-800\.webp\?v=[0-9a-f]{12} 800w")
                self.assertEqual(len(re.findall(r'class="platform-link" data-external-link="(spotify|youtubeMusic|'
                                                r'appleMusic|youtube)"', section)), 4)
                self.assertIn('class="button button-primary music-cta" href="music/">', section)
                self.assertNotIn("Yayında", section)
                self.assertNotIn("FEATURED_WORKS", section)
        broken = dict(SOURCES)
        with self.assertRaisesRegex(render_site.LocaleError, "HOME-FEATURED"):
            original = render_site.FEATURED_WORKS
            try:
                render_site.FEATURED_WORKS = ("w-9999",)
                render_site.render(CATALOG, broken)
            finally:
                render_site.FEATURED_WORKS = original

    def test_home_career_block(self):
        """Görev 245: Hakkımda metninin ardından 3 dilde Kariyer bloğu; 8 madde, en yeni üstte; kişisel iletişim yok."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        firsts = {"tr": "Haziran 2025 – Kasım 2025", "en": "June 2025 – November 2025", "de": "Juni 2025 – November 2025"}
        for locale in ("tr", "en", "de"):
            page = self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "index.html"].decode("utf-8")
            about = page.split('id="hakkimda"', 1)[1].split("</section>\n    </main>", 1)[0]
            with self.subTest(locale=locale):
                self.assertLess(about.index("about-text"), about.index('id="kariyer"'))
                self.assertLess(about.index('id="kariyer"'), about.index('class="social-links"'))
                career = about.split('id="kariyer"', 1)[1]
                self.assertIn(f'>{messages[locale]["home.career.title"]}</h3>', career)
                dates = re.findall(r'<span class="timeline-date">([^<]+)</span><span\s+class="timeline-role">', career)
                self.assertEqual(len(dates), 8)
                self.assertEqual(dates[1], firsts[locale])
                self.assertEqual(dates[0], messages[locale]["home.career.d1"])
                self.assertIn('<a href="#projeler">' + messages[locale]["home.career.indieOrg"] + "</a>", career)
                self.assertEqual(len(re.findall(r"<li>[^<]+</li>", career.split('class="skill-chips"', 1)[1]
                                                .split("</ul>", 1)[0])), 11)
                self.assertIn("Hacettepe", career)
                lowered = page.lower()
                for banned in ("hotmail", "tel:", "+90", "doğum", "geburt", "date of birth", "cv.pdf"):
                    self.assertNotIn(banned, lowered)
                if locale != "tr":
                    for tr_text in ("Kariyer", "Haziran", "Kasım", "ana dil", "Yetkinlikler"):
                        self.assertNotIn(">" + tr_text, career)

    def test_home_career_linkedin_button(self):
        """Görev 250: Kariyer bloğunun sonunda 3 dilde LinkedIn düğmesi; adres yalnız external-links.js anahtarından."""
        expected = {"tr": ("LinkedIn'de tam profil", "Ünal Büyüksungur LinkedIn profilini aç"),
                    "en": ("Full profile on LinkedIn", "Open Ünal Büyüksungur's LinkedIn profile"),
                    "de": ("Vollständiges Profil auf LinkedIn", "LinkedIn-Profil von Ünal Büyüksungur öffnen")}
        script = (ROOT / "v2/external-links.js").read_text(encoding="utf-8")
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        for locale, (text, label) in expected.items():
            page = self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "index.html"].decode("utf-8")
            career = page.split('id="kariyer"', 1)[1].split('class="social-links"', 1)[0]
            with self.subTest(locale=locale):
                buttons = re.findall(r'<a class="button button-secondary" data-external-link="linkedin"\s+'
                                     r'data-external-label="([^"]+)">([^<]+)</a>', career)
                self.assertEqual([(html.unescape(a), html.unescape(b)) for a, b in buttons], [(label, text)])
                self.assertGreater(career.index('class="career-linkedin"'), career.index('id="egitim-baslik"'))
                self.assertNotIn("linkedin.com", page)
                self.assertIn(f'{locale}: "{messages[locale]["music.newTab"]}"', script)

    def test_brand_names_are_not_turkish_uppercased(self):
        """Görev 251: CSS ile büyük harfe çevrilen marka adları lang="en" taşır (LİNKEDİN/TİKTOK olmasın)."""
        home = self.pages["v2/index.html"].decode("utf-8")
        platforms = re.findall(r"<span\b([^>]*\bdata-external-platform\b[^>]*)>([^<]+)</span>", home)
        self.assertEqual([name for _, name in platforms],
                         ["Spotify", "YouTube Music", "Apple Music", "YouTube",
                          "LinkedIn", "Instagram", "Facebook", "TikTok"])
        for attributes, name in platforms:
            self.assertIn('lang="en"', attributes, name)
        for marked in ('<span class="card-tags" lang="en">Shopier · Etsy</span>',
                       '<span class="badge" lang="en">Shopier</span>', '<span class="badge" lang="en">Etsy</span>'):
            self.assertIn(marked, home)
        catalog = self.pages["v2/music/index.html"].decode("utf-8")
        self.assertEqual(len(re.findall(r'data-external-platform lang="en">', catalog)), 4)
        self.assertIn('<p class="studio-eyebrow" lang="en">UNAI Music Studio</p>',
                      self.pages["v2/studio/video/index.html"].decode("utf-8"))
        self.assertIn('<p class="footer-brand" lang="en">',
                      (ROOT / "v2/perspective/index.html").read_text(encoding="utf-8"))
        self.assertIn('"w-0075": "en"', (ROOT / "v2/music/work/work.js").read_text(encoding="utf-8"))

    def test_turkish_only_pages_and_links(self):
        """Görev 221: blog ve yazı sayfaları yalnız TR; EN/DE sayfaları TR sayfalarına bağlanır.
        Görev 231: gizlilik üç dillidir; EN/DE sayfaları kendi dilindeki gizlilik sayfasına bağlanır."""
        production = render_site.render(CATALOG, SOURCES, "production")
        blog = production["v2/blog/index.html"].decode("utf-8")
        self.assertIn('<link rel="canonical" href="https://unalbuyuksungur.com/blog/">', blog)
        self.assertIn('<meta name="robots" content="noindex, follow">', blog)  # Görev 222
        self.assertIn('<meta property="og:type" content="website">', blog)
        self.assertIn('<link rel="canonical" href="https://unalbuyuksungur.com/privacy/">',
                      production["v2/privacy/index.html"].decode("utf-8"))
        for slug, url in render_site.BLOG_POSTS.items():
            post = production[f"v2/blog/{slug}/index.html"].decode("utf-8")
            self.assertIn(f'<link rel="canonical" href="{url}">', post)
            self.assertIn(f'<meta property="og:url" content="{url}">', post)
            self.assertIn('<meta property="og:type" content="article">', post)  # Görev 222
            self.assertNotIn('name="robots"', post)
            self.assertIn(f'href="{url}" target="_blank" rel="noopener">Blogda oku →</a>', post)
            self.assertIn(f'id="{slug}"', blog)
        for rel in render_site.TR_PAGES:
            self.assertNotIn("hreflang", production[rel].decode("utf-8"), rel)
        # Görev 223: not yalnız EN/DE ana sayfada; TR ana sayfada ve başlıkta "V2" yok.
        tr_home = self.pages["v2/index.html"].decode("utf-8")
        self.assertNotIn("lang-note", tr_home)
        self.assertNotIn("Yazılar Türkçedir.", tr_home)
        self.assertIn("<title>Ünal Büyüksungur | Digital World</title>", tr_home)
        self.assertNotIn("Digital World V2", "".join(p.decode("utf-8") for p in self.pages.values()))
        for locale, note in (("en", "Articles are in Turkish."), ("de", "Die Artikel sind auf Türkisch.")):
            home = self.pages[f"v2/{locale}/index.html"].decode("utf-8")
            self.assertIn(note, home)
            self.assertEqual(home.count('href="../blog/#'), 3)
            self.assertIn('href="privacy/"', home)
            self.assertIn('href="../privacy/"', self.pages[f"v2/{locale}/studio/index.html"].decode("utf-8"))
            self.assertIn('href="../../privacy/"',
                          self.pages[f"v2/{locale}/music/work/w-0001.html"].decode("utf-8"))
        # Menü: Galeri yok, Mağaza var (3 dilde aynı sıra).
        for source in ("v2/index.html", "v2/music/index.html", "v2/music/work/index.html", "v2/studio/index.html",
                       "v2/privacy/index.html", *render_site.TR_PAGES):
            nav = SOURCES[source].decode("utf-8").split('<ul class="nav-list">', 1)[1].split("</ul>", 1)[0]
            visible = re.sub(r"<!--.*?-->", "", nav, flags=re.S)
            self.assertEqual(re.findall(r">([^<]+)</a>", visible),
                             ["Müzik", "Podcast", "Sosyal Medya", "Müzik Stüdyosu", "Dijital Projeler", "Yazılar", "Mağaza", "Hakkımda"], source)

    def test_privacy_page_single_language_and_contact(self):
        """Görev 231: gizlilik sayfası her dilde tek dil (önceden TR sayfanın sonunda sabit EN/DE bölümler vardı);
        LinkedIn yok, iletişimde Instagram ve destek e-postası var."""
        foreign = {"tr": (r"Datenschutz", r"Kontakt", r"\bSie\b", r"Privacy", r"\bContact\b", r"You can"),
                   "en": (r"Gizlilik", r"İletişim", r"ulaşabilirsiniz", r"Datenschutz", r"Kontakt", r"\bSie\b"),
                   "de": (r"Gizlilik", r"İletişim", r"ulaşabilirsiniz", r"Privacy", r"\bContact\b", r"You can")}
        contact = {"tr": "İletişim için Instagram üzerinden ya da destek@unalbuyuksungur.com adresinden ulaşabilirsiniz.",
                   "en": "You can reach me on Instagram or at destek@unalbuyuksungur.com.",
                   "de": "Sie erreichen mich über Instagram oder unter destek@unalbuyuksungur.com."}
        self.assertNotIn("linkedin", SOURCES["v2/privacy/index.html"].decode("utf-8").lower())
        for locale, words in foreign.items():
            with self.subTest(locale=locale):
                page = self.pages[f"v2/{'' if locale == 'tr' else locale + '/'}privacy/index.html"].decode("utf-8")
                self.assertIn(f'<html lang="{locale}">', page)
                article = page.split('<article class="post privacy">', 1)[1].split("</article>", 1)[0]
                self.assertNotRegex(article, r"\slang=")  # dile özel gömülü bölüm yok
                for word in words:
                    self.assertNotRegex(page, word)
                self.assertNotIn("linkedin", page.lower())
                self.assertIn('href="mailto:destek@unalbuyuksungur.com"', article)
                self.assertIn('data-external-link="instagram"', article)
                last = html.unescape(re.sub(r"<[^>]+>", "", article.rsplit("<p>", 1)[1]))
                self.assertEqual(" ".join(last.split()), contact[locale])

    def test_studio_submenu_in_every_header(self):
        """Görev 231: her header'da Müzik Stüdyosu alt paneli; Şarkı stüdyoya gider.
        Görev 240: Video etkin, kendi dilindeki studio/video/ sayfasına gider; aktif sayfada dolu altın."""
        labels = {"tr": ("ŞARKI", "VİDEO"), "en": ("SONG", "VIDEO"), "de": ("SONG", "VIDEO")}
        pages = {rel: data.decode("utf-8") for rel, data in self.pages.items()}
        pages["v2/music/work/index.html"] = SOURCES["v2/music/work/index.html"].decode("utf-8")  # kopyalanan şablon
        for rel, page in pages.items():
            locale = rel.split("/")[1] if rel.split("/")[1] in ("en", "de") else "tr"
            with self.subTest(rel=rel):
                blocks = re.findall(r'<li class="nav-has-sub">(.*?)</li>', page, re.S)
                self.assertEqual(len(blocks), 1)
                block, base = blocks[0], posixpath.dirname(rel)
                trigger = re.search(r'<a class="nav-sub-trigger" aria-haspopup="true" aria-expanded="false" '
                                    r'aria-controls="studio-submenu"\s+href="([^"]*)"', block)
                buttons = re.findall(r'<a class="nav-sub-btn( is-active)?" href="([^"]*)"( aria-current="page")?>'
                                     r'<svg [^>]*>.*?</svg><span>([^<]+)</span></a>', block, re.S)
                self.assertTrue(trigger and len(buttons) == 2, block)
                song, video = buttons
                self.assertEqual(song[1], trigger[1])
                studio = "v2/studio" if locale == "tr" else f"v2/{locale}/studio"
                self.assertEqual(posixpath.normpath(posixpath.join(base, song[1])), studio)
                self.assertEqual(posixpath.normpath(posixpath.join(base, video[1])), studio + "/video")
                on_video = rel.endswith("studio/video/index.html")
                on_song = rel.endswith("studio/index.html")
                self.assertEqual(bool(song[0]), on_song)  # stüdyo sayfasında ŞARKI dolu altın (aktif)
                self.assertEqual((bool(video[0]), bool(video[2])), (on_video, on_video))  # video sayfasında VİDEO
                self.assertEqual((song[3], video[3]), labels[locale])
                self.assertNotRegex(block, r"aria-disabled|is-disabled|nav-sub-soon")
                for pattern, target in ((r'<link rel="stylesheet" href="([^"]*site-nav\.css)">', "v2/site-nav.css"),
                                        (r'<script src="([^"]*site-nav\.js)"></script>', "v2/site-nav.js")):
                    asset = re.search(pattern, page)
                    self.assertTrue(asset)
                    self.assertEqual(posixpath.normpath(posixpath.join(base, asset[1])), target)
        script = (ROOT / "v2/site-nav.js").read_text(encoding="utf-8")
        self.assertIn('event.key === "Escape"', script)
        self.assertIn('setAttribute("aria-expanded"', script)
        self.assertIn('event.pointerType === "touch"', script)
        css = (ROOT / "v2/site-nav.css").read_text(encoding="utf-8")
        self.assertIn(".nav-has-sub:focus-within > .nav-sub", css)
        self.assertIn(".nav-has-sub:hover > .nav-sub", css)

    def test_studio_navigation_and_responsive_styles(self):
        for locale in ("tr", "en", "de"):
            prefix = "" if locale == "tr" else locale + "/"
            for source, route, href in (("v2/index.html", "index.html", "studio/"),
                                        ("v2/music/index.html", "music/index.html", "../studio/"),
                                        ("v2/music/work/index.html", "music/work/index.html", "../../studio/")):
                with self.subTest(locale=locale, route=route):
                    page = (ROOT / source).read_text(encoding="utf-8") if locale == "tr" else \
                        self.pages[f"v2/{prefix}{route}"].decode("utf-8")
                    self.assertIn(f'href="{href}">{ {"tr": "Müzik Stüdyosu", "en": "Music Studio", "de": "Musikstudio"}[locale]}</a>', page)
            studio = (ROOT / "v2/studio/index.html").read_text(encoding="utf-8") if locale == "tr" else \
                self.pages[f"v2/{prefix}studio/index.html"].decode("utf-8")
            for target in ("tr", "en", "de"):
                path = render_site.relative_route(f"v2/{prefix}studio/index.html", target, "studio/")
                self.assertRegex(studio, rf'<a data-locale="{target}" href="{re.escape(path)}"')
        css = (ROOT / "v2/studio/studio.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", css)  # Görev 227: iki paket kartı
        self.assertIn("@media (max-width: 900px)", css)
        self.assertIn("grid-template-columns: 1fr", css)
        self.assertIn("@media (max-width: 860px)", (ROOT / "v2/music/catalog.css").read_text(encoding="utf-8"))

    def test_work_creative_content_unchanged(self):
        ids = {w["id"]: w for w in CATALOG["works"]}
        videos = [r["videos"][0]["videoId"] for r in CATALOG["recordings"] if "videos" in r]
        self.assertEqual((len(ids), len(videos), len(set(videos))), (82, 82, 82))  # Görev 249: hepsinde ana video
        for work_id, work in ids.items():
            for locale in ("tr", "en", "de"):
                prefix = "" if locale == "tr" else locale + "/"
                page = self.pages[f"v2/{prefix}music/work/{work_id}.html"].decode("utf-8")
                self.assertIn(work["title"], html.unescape(page))
                self.assertIn('data-work-id="' + work_id + '"', page)
            for asset in ("lyrics", "story"):
                if work[asset]["status"] == "published":
                    self.assertTrue((ROOT / "v2/music" / work[asset]["file"]).is_file())

    def test_music_eyebrows_and_favicon_for_every_locale(self):
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        self.assertEqual((ROOT / "v2/images/favicon.jpg.jpeg").read_bytes(),
                         (ROOT / "images/favicon.jpg.jpeg").read_bytes())
        for locale in ("tr", "en", "de"):
            prefix = "" if locale == "tr" else locale + "/"
            pages = {
                "home": (ROOT / "v2/index.html").read_text(encoding="utf-8") if locale == "tr"
                else self.pages[f"v2/{locale}/index.html"].decode("utf-8"),
                "catalog": (ROOT / "v2/music/index.html").read_text(encoding="utf-8") if locale == "tr"
                else self.pages[f"v2/{locale}/music/index.html"].decode("utf-8"),
                "work": self.pages[f"v2/{prefix}music/work/w-0025.html"].decode("utf-8"),
            }
            for surface, relative in (("home", "images/" if locale == "tr" else "../images/"),
                                      ("catalog", "../images/" if locale == "tr" else "../../images/"),
                                      ("work", "../../images/" if locale == "tr" else "../../../images/")):
                self.assertIn(f'<link rel="icon" type="image/jpeg" href="{relative}favicon.jpg.jpeg">', pages[surface])
            for surface, keys in (("catalog", ("collections", "catalog")),
                                  ("work", ("work", "video", "lyrics", "story", "listen", "related", "catalog"))):
                rendered = re.findall(r'<p class="eyebrow[^\"]*">([^<]+)</p>', pages[surface])
                for key in keys:
                    with self.subTest(locale=locale, surface=surface, key=key):
                        self.assertIn(messages[locale]["music.eyebrow." + key], rendered)
                        if locale != "tr":
                            self.assertNotIn(messages["tr"]["music.eyebrow." + key], rendered)
        self.assertEqual(render_site.lookup({"tr": messages["tr"], "en": {}}, "en", "music.eyebrow.video"),
                         messages["tr"]["music.eyebrow.video"])

    def test_gorev_249_cekip_gittin_story(self):
        story = (ROOT / "v2/music/content/stories/w-0024.txt").read_text(encoding="utf-8")
        self.assertEqual(story, "Platonik aşkımdan geriye kalanlar. Hiç söyleyemediğim bir sevginin, karşılık "
                         "beklemeden büyüyüp bir gün sessizce uzaklara gidişinin şarkısı. Pişmanlık yok; yalnızca "
                         "o günlerin güzelliği ve bir başına kalakalmanın tuhaf sessizliği var.\n")

    @unittest.skipUnless(shutil.which("node"), "Node.js required for work-page behavior smoke")
    def test_gorev_249_second_video_player(self):
        """Görev 249: ana video önce; ikinci video başlıklı ayrı tıkla-yükle oynatıcı; tek videoda görünüm aynı."""
        _, messages = render_site.load_messages(SOURCES.__getitem__)
        self.assertEqual({loc: messages[loc]["music.anotherVideo"] for loc in ("tr", "en", "de")},
                         {"tr": "Diğer video", "en": "Another video", "de": "Weiteres Video"})
        source = (ROOT / "v2/music/work/work.js").read_text(encoding="utf-8")
        providers = source[source.index("var VIDEO_PROVIDERS = {"):source.index("var TEXTS = {")]
        video_code = source[source.index("function videosFor("):source.index("function renderRelated(")]
        recordings = [r for r in CATALOG["recordings"] if r["id"] in ("r-0079", "r-0080")]
        node = r'''
            const vm = require('node:vm');
            const recordings = JSON.parse(process.argv[2]);
            const el = (tag, attrs = {}, children = []) => ({tag, attrs, children: children.filter(Boolean),
                listeners: {}, classList: {add() {}}, focus() {},
                appendChild(c) { this.children.push(c); }, replaceChildren(...c) { this.children = c; },
                addEventListener(name, fn) { this.listeners[name] = fn; }});
            const dom = {videoSection: {hidden: true}, video: el('div')};
            const context = {dom, el, coverImage: () => el('img'), tr: (key, fallback) => fallback};
            vm.runInNewContext(process.argv[1] + '\nthis.run = renderVideo;', context);
            const all = (n, name) => (n.attrs.className === name ? [n] : []).concat(
                ...n.children.filter(c => typeof c === 'object').map(c => all(c, name)));
            const result = recordings.map(recording => {
                context.run({covers: {}}, recording);
                const players = all(dom.video, 'video-player');
                const before = all(dom.video, 'video-player').filter(p => p.children[0].tag === 'iframe').length;
                const sources = players.map(p => { p.children[0].listeners.click(); return p.children[0].attrs.src; });
                return {before, sources, titles: all(dom.video, 'video-extra-title').map(h => h.attrs.text),
                        notes: all(dom.video, 'video-note').length, top: dom.video.children.map(c => c.attrs.className)};
            });
            console.log(JSON.stringify(result));
        '''
        run = subprocess.run(["node", "-e", node, providers + video_code, json.dumps(recordings)],
                             capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        single, double = json.loads(run.stdout)
        embed = "https://www.youtube-nocookie.com/embed/{}?autoplay=1&rel=0&playsinline=1"
        self.assertEqual(single, {"before": 0, "sources": [embed.format("4-QF9T_Es-0")], "titles": [], "notes": 1,
                                  "top": ["video-player", "video-actions"]})
        self.assertEqual(double, {"before": 0,
                                  "sources": [embed.format("GCt5jw8-AY8"), embed.format("yP1fETMk4Cc")],
                                  "titles": ["Diğer video"], "notes": 1,
                                  "top": ["video-player", "video-actions", "video-extra"]})

    @unittest.skipUnless(shutil.which("node"), "Node.js required for work-page behavior smoke")
    def test_listen_links_are_recording_specific_safe_and_conditional(self):
        source = (ROOT / "v2/music/work/work.js").read_text(encoding="utf-8")
        template = (ROOT / "v2/music/work/index.html").read_text(encoding="utf-8")
        style = (ROOT / "v2/music/work/work.css").read_text(encoding="utf-8")
        self.assertIn('id="work-listen-section" aria-labelledby="listen-title" hidden', template)
        self.assertNotIn("Dinleme bağlantıları yakında eklenecek", source + template)
        self.assertIn("@media (max-width: 560px)", style)
        self.assertIn(".listen-links .button {\n        width: 100%;", style)
        # Üç platform bağlantısı da olan kayıt (Görev 221 sonrası yalnız Spotify bağlantılı kayıtlar da var).
        recording = next(r for r in CATALOG["recordings"]
                         if all(r["links"][key] for key in ("spotify", "appleMusic", "youtubeMusic")))
        messages = {loc: json.loads((ROOT / f"v2/i18n/{loc}.json").read_text(encoding="utf-8"))
                    for loc in ("tr", "en", "de")}
        titles = {"tr": "Müzik Platformlarında Dinle", "en": "Listen on Music Platforms",
                  "de": "Auf Musikplattformen anhören"}
        for locale, title in titles.items():
            self.assertEqual(messages[locale]["music.listenPlatforms"], title)
            page = template if locale == "tr" else self.pages[f"v2/{locale}/music/work/{recording['workId']}.html"].decode("utf-8")
            self.assertIn(f'id="listen-title">{title}</h2>', page)
        platform_code = source[source.index("var LISTEN_PLATFORMS = ["):]
        platform_code = platform_code[:platform_code.index("];\n") + 2]
        url_code = source[source.index("function isHttpsUrl("):source.index("/* ---------- Görseller")]
        listen_code = source[source.index("function renderListen("):source.index("// Seçili kaydın ilk geçerli videosu")]
        smoke_source = platform_code + url_code + listen_code
        small_messages = {loc: {key: value for key, value in entries.items()
                                if key in ("music.spotifyListen", "music.appleListen", "music.youtubeMusicListen", "music.newTab")}
                          for loc, entries in messages.items()}
        node = r'''
            const vm = require('node:vm');
            const source = process.argv[1];
            const recording = JSON.parse(process.argv[2]);
            const messages = JSON.parse(process.argv[3]);
            for (const locale of ['tr', 'en', 'de']) {
                const dom = {listenSection: {hidden: true}, listen: {nodes: [], replaceChildren(...nodes) { this.nodes = nodes; }}};
                const context = {URL, dom, tr: (key, fallback) => messages[locale][key] || fallback,
                    el: (tag, attrs, children = []) => ({tag, attrs, children})};
                vm.runInNewContext(source + '\nthis.run = renderListen;', context);
                const work = {recordings: [recording]};
                const empty = {...recording, links: {spotify: null, appleMusic: null, youtubeMusic: null,
                    youtube: 'https://www.youtube.com/watch?v=abcDEF12345', other: []}};
                context.run(work, empty);
                if (!dom.listenSection.hidden || dom.listen.nodes.length) throw Error('empty section must disappear');
                context.run(work, recording);
                const anchors = dom.listen.nodes[0].children.map(item => item.children[0]);
                if (dom.listenSection.hidden || anchors.length !== 3) throw Error('missing direct links');
                if (anchors.some(a => a.attrs.href !== recording.links[
                    a.attrs.text.includes('Spotify') ? 'spotify' : a.attrs.text.includes('Apple') ? 'appleMusic' : 'youtubeMusic'])) throw Error('wrong destination');
                if (anchors.some(a => a.attrs.target !== '_blank' || a.attrs.rel !== 'noopener noreferrer' || !a.children.length)) throw Error('unsafe navigation');
                const bad = {...recording, links: {...recording.links, spotify: 'https://open.spotify.com/artist/0123456789abcdefABCDEF',
                    appleMusic: 'https://music.apple.com/us/artist/example/123', youtubeMusic: 'https://www.youtube.com/watch?v=abcDEF12345'}};
                context.run(work, bad);
                if (!dom.listenSection.hidden || dom.listen.nodes.length) throw Error('artist/video links rendered');
                context.run(work, {...recording, links: {...recording.links, spotify: 'https://open.spotify.com.evil.test/track/0123456789abcdefABCDEF', appleMusic: '', youtubeMusic: null}});
                if (!dom.listenSection.hidden) throw Error('malformed link rendered');
                context.run(work, {...recording, links: {...recording.links, spotify: null, youtubeMusic: null}});
                if (dom.listenSection.hidden || dom.listen.nodes[0].children.length !== 1 || dom.listen.nodes[0].children[0].children[0].attrs.href !== recording.links.appleMusic) throw Error('single link');
            }
        '''
        result = subprocess.run([shutil.which("node"), "-e", node, smoke_source,
                                 json.dumps({"links": recording["links"], "workId": recording["workId"]}),
                                 json.dumps(small_messages)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js required for runtime behavior smoke")
    def test_runtime_choice_storage_keyboard_native_links_and_url_mapping(self):
        runtime = (ROOT / "v2/i18n/runtime.js").read_text(encoding="utf-8")
        node = r'''
            const vm = require('node:vm');
            const source = process.argv[1];
            const links = ['tr', 'en', 'de'].map(locale => ({ locale, attrs: {}, events: {},
                getAttribute(k) { return k === 'data-locale' ? this.locale : this.attrs[k]; },
                setAttribute(k, v) { this.attrs[k] = v; },
                removeAttribute(k) { delete this.attrs[k]; },
                addEventListener(k, fn) { this.events[k] = fn; }
            }));
            let ready;
            const saved = {};
            const document = { currentScript: {src: 'https://example.test/v2/i18n/runtime.js'},
                addEventListener(k, fn) { if (k === 'DOMContentLoaded') ready = fn; },
                querySelectorAll() { return links; } };
            const window = { location: { pathname: '/v2/en/music/work/w-0014.html', search: '?dil=de', hash: '#lyrics' },
                localStorage: { getItem(k) { return saved[k] || null; }, setItem(k, v) { saved[k] = v; } },
                navigator: { language: 'de' } };
            vm.runInNewContext(source, { document, window, URL });
            if (window.UNAL_UI.locale !== 'en' || window.UNAL_UI.preference() !== 'tr') throw Error('URL/fallback');
            ready();
            if (links[1].attrs['aria-current'] !== 'true' || links[0].attrs['aria-current']) throw Error('selection');
            if (links[2].href !== '/v2/de/music/work/w-0014.html?dil=de#lyrics') throw Error('route');
            links[2].events.click();
            if (window.UNAL_UI.preference() !== 'de') throw Error('preference');
            if (window.UNAL_UI.destination('xx') !== '/v2/music/work/w-0014.html?dil=de#lyrics') throw Error('fallback');
            window.localStorage.getItem = () => { throw Error('blocked'); };
            if (window.UNAL_UI.preference() !== 'tr') throw Error('storage fallback');
        '''
        result = subprocess.run([shutil.which("node"), "-e", node, runtime], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
