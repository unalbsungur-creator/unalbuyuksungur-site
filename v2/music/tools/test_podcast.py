#!/usr/bin/env python3
"""Görev 255–256: podcasts.json şeması, seriler, kapaklar, /podcast/ sayfası, seri filtresi, gizlilik ve menü.

?seri= testi gerçek podcast.js ve freshness.js dosyalarını Node ile sahte bir sayfada çalıştırır.
"""

import hashlib
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from PIL import Image, ImageStat

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_publication  # noqa: E402
import render_site  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
RAW = (ROOT / render_site.PODCASTS).read_bytes()
EPISODES = json.loads(RAW.decode("utf-8"))
CATALOG = json.loads((ROOT / "v2/music/data/catalog.json").read_text(encoding="utf-8"))
COUNTS = {"hicbir-sey": 10, "hayata-olumlu-bak": 10, "mizah": 10, "mevlana": 10, "turizm-anilari": 10,
          "tourismus-stories": 3, "bir-kedi-gordum": 10, "almanca-rehberim": 18, "roportaj": 4, "metaverse": 4}

# podcast.js'i sahte bir sayfada çalıştırır: girdi {search, cards, series, click} -> {visible, pressed, url, order}
PAGE = """
const fs = require("fs");
const input = JSON.parse(process.argv[1]);
const node = (attrs, extra) => Object.assign({ attrs, listeners: {}, hidden: false,
    getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }, setAttribute(n, v) { this.attrs[n] = String(v); },
    addEventListener(n, f) { this.listeners[n] = f; }, closest() { return this; } }, extra);
const cards = input.cards.map(c => node({ "data-id": c[0], "data-series": c[1] },
    { querySelector: () => ({ textContent: c[2] }) }));
const grid = node({}, { children: cards.slice(), appendChild(c) {
    this.children.splice(this.children.indexOf(c), 1); this.children.push(c); } });
const group = chips => node({}, { chips, querySelectorAll: () => chips,
    querySelector: () => chips.find(c => c.attrs["aria-pressed"] === "true"), scrollLeft: 0, clientWidth: 300,
    scrollWidth: 1000, classList: { toggle() {} }, getBoundingClientRect: () => ({ left: 0, width: 300 }) });
const series = group([""].concat(input.series).map((k, i) => node({ "data-series": k },
    { getBoundingClientRect: () => ({ left: i * 100, width: 100 }) })));
const sort = group(["seri", "az"].map(k => node({ "data-sort": k })));
const byId = { "podcast-grid": grid, "podcast-toolbar": node({}), "series-filter": series, "sort-filter": sort,
               "podcast-panel": node({}, { querySelector: () => node({}) }) };
let url = "/podcast/" + input.search;
global.document = { getElementById: id => byId[id], querySelectorAll: () => [] };
global.window = { location: { pathname: "/podcast/", search: input.search, hash: "" },
                  history: { replaceState: (_a, _b, u) => { url = u; } }, addEventListener() {} };
eval(fs.readFileSync(%s, "utf8"));
window.UNAL_FRESH = global.UNAL_FRESH || module.exports;
eval(fs.readFileSync(%s, "utf8"));
for (const [where, value] of input.click || []) {
    const box = where === "series" ? series : sort;
    const chip = box.chips.find(c => (c.attrs["data-series"] ?? c.attrs["data-sort"]) === value);
    box.listeners.click({ target: chip });
}
console.log(JSON.stringify({ url, scrollLeft: series.scrollLeft, visible: grid.children.filter(c => !c.hidden).map(c => c.attrs["data-id"]),
    pressed: series.chips.filter(c => c.attrs["aria-pressed"] === "true").map(c => c.attrs["data-series"]) }));
""" % (json.dumps((ROOT / "v2/music/freshness.js").as_posix()), json.dumps((ROOT / "v2/podcast/podcast.js").as_posix()))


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

    def test_series_distribution_and_episode_titles(self):
        self.assertEqual(len(EPISODES), 89)
        self.assertEqual([key for key, _name, _lang in render_site.PODCAST_SERIES], list(COUNTS))
        self.assertEqual({k: sum(e["series"] == k for e in EPISODES) for k in COUNTS}, COUNTS)
        for episode in EPISODES:
            self.assertFalse(episode["episodeTitle"][0].islower(), episode["id"])
            self.assertNotIn("serisinden:", episode["summary"])

    def test_thumbnails_are_16_9_without_black_side_bars(self):
        for episode in EPISODES:
            for image in episode["webImages"]:
                with Image.open(ROOT / "v2/podcast" / image["path"]) as picture:
                    width, height = picture.size
                    self.assertEqual(width, image["width"])
                    self.assertLessEqual(abs(height - width * 9 / 16), 1, image["path"])
                    grey = picture.convert("L")
                    for box in ((0, 0, 8, height), (width - 8, 0, width, height)):
                        self.assertGreater(ImageStat.Stat(grey.crop(box)).mean[0], 8, image["path"])


class PodcastPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = build_publication.plan(ROOT, CATALOG)
        cls.pages = {rel: data.decode("utf-8") for rel, data in
                     build_publication.render(ROOT, CATALOG, files, "production")[0].items()}

    def page(self, locale):
        return self.pages["v2/" + ("" if locale == "tr" else locale + "/") + "podcast/index.html"]

    def test_page_is_built_in_three_languages_without_youtube_requests(self):
        order = [key for key, _name, _lang in render_site.PODCAST_SERIES]
        expected = [e["id"] for e in sorted(EPISODES, key=lambda e: (order.index(e["series"]), e["id"]))]
        for locale, everything in (("tr", "Tümü"), ("en", None), ("de", None)):
            page = self.page(locale)
            self.assertEqual(page.count('class="work-card"'), len(EPISODES), locale)
            self.assertEqual(page.count('class="podcast-summary" lang="tr"'), len(EPISODES))
            self.assertEqual(re.findall(r'data-id="(p-\d{4})"', page), expected)
            # Kartlarda tarih yok.
            self.assertNotIn("<time", page)
            self.assertNotRegex(page, r"(Nisan|April) 20\d\d")
            chips = re.findall(r'data-series="([^"]*)" aria-pressed="(?:true|false)">(.*?)'
                               r'<span class="chip-count"> · (\d+)</span></button>', page)
            self.assertEqual({key: int(n) for key, _label, n in chips}, {"": 89, **COUNTS})
            if everything:
                self.assertEqual(chips[0][1], everything)
            self.assertIn('<span lang="de">Tourismus Stories</span>', page)
            self.assertIn('<span lang="tr">Mizah</span>', page)
            # Sayfa açılışında YouTube/ytimg'den hiçbir şey yüklenmez: yalnız tıklanacak bağlantılar.
            self.assertNotIn("ytimg", page)
            self.assertNotIn("<iframe", page)
            self.assertNotRegex(page, r'(src|srcset)="[^"]*youtu')
            self.assertNotRegex(page, r'<link [^>]*href="[^"]*youtu')
        for episode in EPISODES:
            self.assertIn(html.escape(episode["summary"], quote=False), self.page("en"))  # özet çevrilmez
        self.assertIn('<a href="https://www.youtube.com/@casthink5223" target="_blank" rel="noopener noreferrer">',
                      self.page("tr"))

    def test_privacy_page_describes_web_analytics(self):
        sentences = {"tr": "Cloudflare Web Analytics kullanılır. Bu araç çerez kullanmaz",
                     "en": "Cloudflare Web Analytics is used",
                     "de": "Cloudflare Web Analytics eingesetzt"}
        for locale, sentence in sentences.items():
            prefix = "" if locale == "tr" else locale + "/"
            page = html.unescape(self.pages[f"v2/{prefix}privacy/index.html"])
            self.assertIn(sentence, page, locale)
            self.assertIn({"tr": "Site çerez kullanmaz.", "en": "The site does not use cookies.",
                           "de": "Die Website verwendet keine Cookies."}[locale] + " ", page, locale)
        for rel, page in self.pages.items():
            self.assertNotRegex(html.unescape(page), r"analiz \(analytics\) aracı kullanmaz|no cookies or analytics"
                                r"|keine Cookies oder Analysedienste", rel)

    def test_mobile_series_filter_is_one_scrollable_row(self):
        css = (ROOT / "v2/podcast/podcast.css").read_text(encoding="utf-8")
        mobile = css[css.index("@media (max-width: 768px)"):]
        for rule in ("flex-wrap: nowrap;", "overflow-x: auto;", "white-space: nowrap;", "flex-shrink: 0;",
                     "scroll-snap-type: x proximity;", "mask-image:"):
            self.assertIn(rule, mobile)

    @unittest.skipUnless(shutil.which("node"), "Node gerekir")
    def test_series_filter_follows_the_url(self):
        cards = [["p-0012", "mizah", "Avcı"], ["p-0011", "hayata-olumlu-bak", "Zeytin"],
                 ["p-0013", "mizah", "Çay"]]

        def run(search, click=()):
            data = {"search": search, "cards": cards, "series": list(COUNTS), "click": list(click)}
            out = subprocess.run(["node", "-e", PAGE, json.dumps(data)], capture_output=True, text=True,
                                 encoding="utf-8", check=True).stdout
            return json.loads(out)

        chosen = run("?seri=mizah")
        self.assertEqual((chosen["visible"], chosen["pressed"], chosen["url"]),
                         (["p-0012", "p-0013"], ["mizah"], "/podcast/?seri=mizah"))
        self.assertEqual(chosen["scrollLeft"], 200)  # 4. düğme (sol 300) 300 px'lik şeridin ortasına
        for invalid in ("", "?seri=yok"):
            all_cards = run(invalid)
            self.assertEqual((len(all_cards["visible"]), all_cards["pressed"], all_cards["url"]), (3, [""], "/podcast/"))
        self.assertEqual(run("?seri=mizah", [("series", "")])["url"], "/podcast/")
        self.assertEqual(run("", [("sort", "az")])["visible"], ["p-0012", "p-0013", "p-0011"])
        self.assertEqual(run("", [("sort", "az"), ("sort", "seri")])["visible"], ["p-0012", "p-0011", "p-0013"])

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
