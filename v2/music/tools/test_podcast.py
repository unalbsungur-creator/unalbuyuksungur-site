#!/usr/bin/env python3
"""Görev 255: podcasts.json şeması, küçük resimler, /podcast/ sayfası ve menü bağlantısı."""

import hashlib
import json
import posixpath
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_publication  # noqa: E402
import render_site  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
RAW = (ROOT / render_site.PODCASTS).read_bytes()
EPISODES = json.loads(RAW.decode("utf-8"))
CATALOG = json.loads((ROOT / "v2/music/data/catalog.json").read_text(encoding="utf-8"))


class PodcastDataTests(unittest.TestCase):
    def test_schema_and_rules(self):
        self.assertEqual(render_site.load_podcasts(RAW), EPISODES)
        self.assertEqual([e["id"] for e in EPISODES], [f"p-{n:04d}" for n in range(1, len(EPISODES) + 1)])
        dates = [e["publishedAt"] for e in EPISODES]
        self.assertEqual(dates, sorted(dates))  # kimlikler eskiden yeniye
        for key, bad in (("youtubeId", EPISODES[1]["youtubeId"]), ("publishedAt", "2022-02-30"),
                         ("summary", "a" * 221), ("title", ""), ("duration", 0)):
            broken = [dict(EPISODES[0], **{key: bad}), EPISODES[1]]
            with self.assertRaisesRegex(render_site.LocaleError, "PODCAST", msg=key):
                render_site.load_podcasts(json.dumps(broken).encode("utf-8"))

    def test_every_episode_has_its_thumbnails(self):
        for episode in EPISODES:
            for image in episode["webImages"]:
                data = (ROOT / "v2/podcast" / image["path"]).read_bytes()
                self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), (image["sha256"], image["bytes"]))
        self.assertEqual(len(list((ROOT / "v2/podcast/thumbs").iterdir())), 2 * len(EPISODES))


class PodcastPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = build_publication.plan(ROOT, CATALOG)
        cls.pages = {rel: data.decode("utf-8") for rel, data in
                     build_publication.render(ROOT, CATALOG, files, "production")[0].items()}

    def page(self, locale):
        return self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "podcast/index.html"]

    def test_page_is_built_in_three_languages_without_youtube_requests(self):
        for locale, date in (("tr", "Nisan 2022"), ("en", "April 2022"), ("de", "April 2022")):
            page = self.page(locale)
            self.assertEqual(page.count('class="work-card"'), len(EPISODES), locale)
            self.assertEqual(page.count('class="podcast-summary" lang="tr"'), len(EPISODES))
            self.assertIn(date, page)
            # Sayfa açılışında YouTube/ytimg'den hiçbir şey yüklenmez: yalnız tıklanacak bağlantılar.
            self.assertNotIn("ytimg", page)
            self.assertNotIn("<iframe", page)
            self.assertNotRegex(page, r'(src|srcset)="[^"]*youtu')
            self.assertNotRegex(page, r'<link [^>]*href="[^"]*youtu')
            self.assertEqual(re.findall(r'data-id="(p-\d{4})"', page)[0], EPISODES[-1]["id"])
        for episode in EPISODES:
            self.assertIn(episode["summary"].split("“")[0], self.page("en"))  # özet çevrilmez
        self.assertIn('<a href="https://www.youtube.com/@casthink5223" target="_blank" rel="noopener noreferrer">',
                      self.page("tr"))

    def test_menu_links_every_page_to_the_podcast_of_its_language(self):
        for rel, page in self.pages.items():
            links = re.findall(r'<a href="([^"]*)"(?: aria-current="page")?>Podcast</a></li>', page)
            self.assertEqual(len(links), 1, rel)
            locale = re.match(r"v2/(?:(en|de)/)?", rel).group(1)
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), links[0]))
            self.assertEqual(target, "v2/" + (locale + "/" if locale else "") + "podcast", rel)
        self.assertIn('<a href="/podcast/">Podcast</a>', (ROOT / "v2/404.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
