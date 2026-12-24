#!/usr/bin/env python3
"""Görev 262: accounts.json şeması, görüntüler, /social/ sayfası (TR/EN/DE), menü ve yasaklı içerik."""

import hashlib
import json
import posixpath
import re
import sys
import unittest
from pathlib import Path

from PIL import Image

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_publication  # noqa: E402
import render_site  # noqa: E402
import social_shot_bg  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
RAW = (ROOT / render_site.ACCOUNTS).read_bytes()
ACCOUNTS = json.loads(RAW.decode("utf-8"))
VISIBLE = [a for a in ACCOUNTS if not a["hidden"]]
CATALOG = json.loads((ROOT / "v2/music/data/catalog.json").read_text(encoding="utf-8"))
MESSAGING = re.compile(r"whatsapp|telegram|wa\.me/|//t\.me/", re.I)
LABELS = {"tr": "Sosyal Medya", "en": "Social Media", "de": "Soziale Medien"}


class SocialDataTests(unittest.TestCase):
    def test_schema_order_and_hidden_accounts(self):
        self.assertEqual([a["id"] for a in render_site.load_accounts(RAW)], [a["id"] for a in ACCOUNTS])
        self.assertEqual([a["order"] for a in ACCOUNTS], list(range(1, 21)))
        self.assertEqual([a["id"] for a in ACCOUNTS if a["hidden"]], [])
        self.assertEqual({a["id"]: a["url"] for a in VISIBLE}["facebook-nextpointtr"],
                         "https://www.facebook.com/profile.php?id=61597052793161")
        self.assertEqual(len(VISIBLE), 20)
        for key, bad in (("url", "http://example.com"), ("url", None), ("platform", "whatsapp"), ("shot", [])):
            with self.assertRaisesRegex(render_site.LocaleError, "SOCIAL", msg=key):
                render_site.load_accounts(json.dumps([dict(ACCOUNTS[0], **{key: bad})]).encode("utf-8"))

    def test_every_shot_has_its_bottom_row_colour(self):
        for account in ACCOUNTS:
            self.assertRegex(account["shotBg"], r"^#[0-9a-f]{6}$", account["id"])
            path = ROOT / "v2/social" / account["shot"][-1]["path"]
            self.assertEqual(account["shotBg"], social_shot_bg.bottom_color(path), account["id"])
            self.assertEqual(account["shotEdge"], social_shot_bg.bottom_edge(path, account["shotBg"]), account["id"])
        for bad in (None, "white"):
            with self.assertRaisesRegex(render_site.LocaleError, "shotBg"):
                render_site.load_accounts(json.dumps([dict(ACCOUNTS[0], shotBg=bad)]).encode("utf-8"))

    def test_visible_links_are_https(self):
        for account in VISIBLE:
            self.assertTrue(account["url"].startswith("https://"), account["id"])
            self.assertTrue(account["url"].isascii(), account["id"])  # Türkçe harfler yüzde kodlu

    def test_every_shot_has_both_webp_files(self):
        for account in ACCOUNTS:
            for image in account["shot"] or []:
                path = ROOT / "v2/social" / image["path"]
                data = path.read_bytes()
                self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), (image["sha256"], image["bytes"]))
                with Image.open(path) as picture:
                    self.assertEqual((picture.format, picture.size), ("WEBP", (image["width"], image["height"])))

    def test_old_facebook_addresses_hold_only_the_clean_image(self):
        """Görev 266: facebook-unal-{400,800}.webp silinmez; eski (çocuklu kapaklı) görüntünün adreslerini
        kapatır. İçerik facebook-unal-profil-* ile birebir aynı kalmalı; eski görüntü geri gelmemeli."""
        for width in (400, 800):
            old, new = (ROOT / f"v2/social/shots/{name}-{width}.webp" for name in ("facebook-unal", "facebook-unal-profil"))
            self.assertEqual(hashlib.sha256(old.read_bytes()).hexdigest(), hashlib.sha256(new.read_bytes()).hexdigest())
        self.assertNotRegex(RAW.decode("utf-8"), r"facebook-unal-(400|800)\.webp")


class SocialPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = build_publication.plan(ROOT, CATALOG)
        cls.pages = {rel: data.decode("utf-8") for rel, data in
                     build_publication.render(ROOT, CATALOG, files, "production")[0].items()}

    def page(self, locale, route="social/"):
        return self.pages["v2/" + ("" if locale == "tr" else locale + "/") + route + "index.html"]

    def test_page_in_three_languages(self):
        for locale in ("tr", "en", "de"):
            page = self.page(locale)
            cards = re.findall(r'<a class="phone" [^>]*href="([^"]*)" target="_blank" rel="noopener noreferrer" '
                               r'aria-label="([^"]*)">', page)
            self.assertEqual([url for url, _ in cards], [a["url"] for a in VISIBLE], locale)
            suffix = {"tr": "(yeni sekmede açılır)", "en": "(opens in a new tab)", "de": "(öffnet in neuem Tab)"}
            self.assertTrue(all(label.endswith(suffix[locale]) and " — " in label for _, label in cards), locale)
            chips = dict(re.findall(r'data-platform="([^"]*)" aria-pressed="(?:true|false)">[^<]*'
                                    r'<span class="chip-count"> · (\d+)</span>', page))
            self.assertEqual({k: int(v) for k, v in chips.items()},
                             {"": 20, "instagram": 5, "youtube": 6, "tiktok": 3, "facebook": 2, "linkedin": 1,
                              "threads": 1, "x": 1, "nsosyal": 1})
            self.assertIn(f"<h1 id=\"intro-baslik\">{LABELS[locale]}</h1>", page)
            for src in re.findall(r'<img src="([^"?]*shots/[^"?]*)\?v=[0-9a-f]{12}"', page):
                rel = "v2/" + ("" if locale == "tr" else locale + "/") + "social"
                self.assertTrue((ROOT / posixpath.normpath(posixpath.join(rel, src))).is_file() or
                                (ROOT / "v2/social/shots" / posixpath.basename(src)).is_file(), src)

    def test_no_embeds_or_external_scripts(self):
        for locale in ("tr", "en", "de"):
            page = self.page(locale)
            self.assertNotRegex(page, r"<(iframe|embed|object)\b", locale)
            self.assertNotRegex(page, r'<(script|img|source)\b[^>]*\s(src|srcset)="(https?:)?//', locale)
        self.assertNotRegex((ROOT / "v2/social/social.js").read_text(encoding="utf-8"), r"fetch\(|https?://|iframe")

    def test_menu_has_the_tab_in_every_language(self):
        for rel, page in self.pages.items():
            locale = re.match(r"v2/(?:(en|de)/)?", rel).group(1) or "tr"
            nav = page.split('<ul class="nav-list">', 1)[1].split("</ul>", 1)[0]
            links = re.findall(r'Podcast</a></li>\s*<li><a href="([^"]*)"(?: aria-current="page")?>([^<]*)</a>', nav)
            self.assertEqual([label for _, label in links], [LABELS[locale]], rel)
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), links[0][0]))
            self.assertEqual(target, "v2/" + ("" if locale == "tr" else locale + "/") + "social", rel)

    def test_home_links_to_all_accounts(self):
        for locale, text in (("tr", "Tüm hesaplar →"), ("en", "All accounts →"), ("de", "Alle Konten →")):
            self.assertIn(f'<p class="social-all"><a href="social/">{text}</a></p>', self.page(locale, ""))

    def test_no_messaging_apps_as_accounts(self):
        """WhatsApp/Telegram hesap ya da bağlantı olarak yok. (Stüdyo SSS'si ve yasal metinlerdeki WhatsApp
        teslim kanalı cümleleri sosyal hesap değildir; kapsam dışıdır.)"""
        self.assertNotRegex(RAW.decode("utf-8"), MESSAGING)
        for rel, page in self.pages.items():
            self.assertNotRegex(page, r'href="[^"]*(wa\.me|whatsapp|telegram|//t\.me)', rel)
            self.assertNotRegex(page.split('<ul class="nav-list">', 1)[1].split("</ul>", 1)[0], MESSAGING, rel)
            if rel.endswith(("social/index.html",)) or re.fullmatch(r"v2/((en|de)/)?index\.html", rel):
                self.assertNotRegex(page, MESSAGING, rel)

    def test_birth_date_appears_nowhere(self):
        texts = dict(self.pages)
        for path in (ROOT / "v2").rglob("*"):
            if path.suffix in (".html", ".js", ".json", ".css", ".txt"):
                texts[path.as_posix()] = path.read_text(encoding="utf-8")
        for rel, text in texts.items():
            self.assertNotRegex(text, r"14 Mayıs 1973|Doğum tarihi", rel)


if __name__ == "__main__":
    unittest.main()
