#!/usr/bin/env python3
"""V2 yayın paketi oluşturucusunun güvenlik ve regresyon testi (unittest).

Görev 31: build_publication.py yalnızca allowlist'teki dosyaları bayt bayt kopyalamalı; araçlar, README,
emekli söz dosyaları ve Git yapılandırması pakete girmemeli; yol aşımı, sembolik bağ, eksik/bozuk
dosya ve beklenmeyen dosyada build durmalı ve mevcut çıktı bozulmamalı. Her test deponun geçici bir
kopyasında çalışır; gerçek kaynak dosyalara ve depo köküne hiçbir şey yazılmaz.

Kullanım:
    python v2/music/tools/test_build_publication.py
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.dont_write_bytecode = True  # v2/ altında __pycache__ oluşmasın (herkese açık klasör)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_publication as bp  # noqa: E402

REPO = bp.DEFAULT_ROOT
SCRIPT = Path(bp.__file__).resolve()
CATALOG = json.loads((REPO / bp.CATALOG).read_text(encoding="utf-8"))
PODCASTS = json.loads((REPO / bp.render_site.PODCASTS).read_text(encoding="utf-8"))
ACCOUNTS = json.loads((REPO / bp.render_site.ACCOUNTS).read_text(encoding="utf-8"))
EXCLUDED = ("v2/music/data/README.md", "v2/music/content/lyrics/r-0058.txt",
            "v2/music/content/lyrics/r-0065.txt", ".gitignore", ".gitattributes")
PAGES = {f"v2/music/work/{w['id']}.html" for w in CATALOG["works"]}  # Görev 73: üretilen statik eser sayfaları
LOCALE_PAGES = {f"v2/{locale}/music/work/{w['id']}.html" for locale in ("en", "de")
                for w in CATALOG["works"]}
LOCALE_SHELLS = {f"v2/{locale}/{route}index.html" for locale in ("en", "de")
                 for route in ("", "music/", "music/work/", "studio/", "privacy/", "studio/video/", "podcast/", "social/")}
# Görev 220: TR kabuk sayfaları da profile göre SEO etiketleriyle üretilir.
ALL_PAGES = PAGES | LOCALE_PAGES | LOCALE_SHELLS | set(bp.RENDERED_SHELLS)
# Görev 221: yalnız Türkçe blog, yazı ve gizlilik sayfaları da üretilir.
ALL_PAGES |= set(bp.render_site.TR_PAGES)
SHELLS = LOCALE_SHELLS | set(bp.RENDERED_SHELLS)
# Görev 73 öncesindeki _headers baytları: preview noindex korunmalı, dosya birebir aynı kalmalı.
HEADERS_BEFORE = ("# build_publication.py tarafından üretildi; elle düzenlemeyin.\n/*\n  X-Robots-Tag: noindex\n"
                  "  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n").encode("utf-8")


def expected_web_files():
    """Allowlist, oluşturucudan bağımsız olarak yeniden hesaplanır."""
    files = (set(bp.SITE_FILES) - set(bp.RENDERED_PAGES) - set(bp.BUILD_INPUTS)) | {bp.CATALOG,
                                                                                   bp.MUSIC + "data/schema.json"}
    files |= {bp.LEGACY_IMAGES + name for name in bp.LEGACY_V1_IMAGES}
    for work in CATALOG["works"]:
        files |= {bp.MUSIC + work[k]["file"] for k in ("lyrics", "story") if work[k]["status"] == "published"}
    files |= {bp.MUSIC + i["path"] for c in CATALOG["covers"] for i in c["webImages"]}
    # Görev 255: podcast küçük resimleri
    files |= {bp.PODCAST + i["path"] for e in PODCASTS for i in e["webImages"]}
    # Görev 262: yalnız görünür sosyal medya hesaplarının görüntüleri
    files |= {bp.SOCIAL + i["path"] for a in ACCOUNTS if not a["hidden"] for i in a["shot"] or []}
    # Görev 266: eski kişisel Facebook adreslerini temiz görüntüyle kapatan iki dosya (silinmemeli)
    files |= {bp.SOCIAL + old for old in bp.CLOSED_SHOT_URLS}
    return files


def unversioned(data):
    """Görev 239: kopyalanan HTML'de yalnız yerel .js/.css adreslerine ?v= eklenir; geri kalan baytlar aynıdır."""
    return re.sub(rb'(\.(?:js|css))\?v=[0-9a-f]{10}"', rb'\1"', data)


def published(paths):
    """Görev 220: paket yolları (v2/ öneki düşer, V1 görselleri images/ altında)."""
    return {bp.published_path(rel) for rel in paths}


def quiet(*_args):
    pass


class BuildPublicationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        base = Path(self._tmp.name)
        self.root = base / "repo"
        self.outside = base / "outside"
        self.outside.mkdir()
        # Deponun kopyası: V1 kök dosyaları, Git yapılandırması ve bütün izlenen V2 dosyaları (tools/ dahil).
        tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True,
                                 check=True).stdout.decode("utf-8").split("\0")
        for rel in filter(None, tracked):
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / rel, dest)
        # Commit öncesi yerel kabulde allowlist'e yeni eklenen, henüz izlenmeyen site dosyalarını da kapsa.
        for rel in bp.SITE_FILES:
            dest = self.root / rel
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPO / rel, dest)

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, out="_site", **kwargs):
        return bp.build(self.root, Path(out), log=quiet, **kwargs)

    def assert_fails(self, code, out="_site", **kwargs):
        with self.assertRaises(bp.BuildError) as ctx:
            self.build(out, **kwargs)
        self.assertIn(code, str(ctx.exception))
        leftovers = [p.name for p in self.root.iterdir() if ".staging-" in p.name or ".previous-" in p.name]
        self.assertEqual(leftovers, [], "yarım kalmış staging klasörü")

    def tree(self, out="_site"):
        base = self.root / out
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}

    # --- Paket içeriği ---

    def test_output_is_exactly_the_allowlist(self):
        manifest = self.build()
        web = expected_web_files()
        self.assertEqual(len(web), 507 + 2 * len(PODCASTS))  # Görev 266: +2 kapatma görüntüsü; Görev 264: +2 (Next Point TR Facebook); Görev 262: +38 sosyal görüntü, +social.css/js; Görev 260: proje görselleri 8 -> 10; Görev 259: +1 proje görseli (7 -> 8); Görev 242: proje görselleri 6 -> 7;  # Görev 236: +30 WebP. V1 favicon, V2 favicon ile aynı paket yoluna düşer (alias)
        self.assertEqual(len(PAGES), 82)  # Görev 236: +10 "Yakında" eser
        generated = {"_headers", "_redirects", "robots.txt"}
        self.assertEqual(set(self.tree()), published(web) | published(ALL_PAGES) | generated)
        self.assertEqual(len(self.tree()), 965)  # Görev 266: +2; Görev 264: +2; Görev 262: +43; Görev 260: +2 proje görseli; Görev 259: +1 proje görseli; Görev 242: +1 proje görseli; Görev 240: + video sayfası (TR/EN/DE)
        self.assertEqual([n for n in self.tree() if n.startswith(("v2/", "legacy/"))], [])
        self.assertEqual((manifest["webFiles"], manifest["copiedFiles"], manifest["renderedPages"]), (962, 684, 278))
        self.assertEqual(manifest["totalOutputFiles"], 965)
        self.assertEqual(manifest["profile"], "preview")
        self.assertEqual(manifest["groups"], {"site": 48, "data": 2, "lyrics": 78, "stories": 78, "webp": 246,
                                               "legacyImages": 12, "podcastThumbs": 178, "socialShots": 42, "pages": 278})
        self.assertEqual([(a["path"], a["source"], a["sameAs"]) for a in manifest["aliases"]],
                         [("images/favicon.jpg.jpeg", "v2/legacy/v1-images/favicon.jpg.jpeg",
                           "v2/images/favicon.jpg.jpeg")])

    def test_project_portfolio_policy(self):
        source = (REPO / "v2/index.html").read_text(encoding="utf-8")
        section = source.split('<section class="projects"', 1)[1].split('</section>', 1)[0]
        # Görev 242: Next Point Monitor, Next Point TR'nin hemen arkasında; OpenFAOS'un görünen adı FAOS.
        projects = ("MINDOT", "Next Point TR", "Next Point Monitoring", "FAOS", "TRALVID Agency", "TRALVID Hotel", "TRALVID Tour Operator",
                    "İŞTEÇ", "Dilek Kutum", "3. Devre Halı Saha")
        positions = [section.index(f"<h3>{name}</h3>") for name in projects]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(section.count('<article class="project-card">'), 10)
        self.assertEqual(section.count('class="project-media" href='), 3)
        self.assertEqual(section.count('class="project-link" href='), 3)
        self.assertEqual(section.count('target="_blank"'), 6)
        self.assertEqual(section.count('rel="noopener noreferrer"'), 6)
        self.assertEqual(section.count('loading="lazy" decoding="async"'), 10)
        self.assertEqual(section.count('width="1200" height="675"'), 10)
        self.assertEqual(section.count('class="project-status"'), 10)
        self.assertEqual(section.count('alt="'), 10)
        self.assertEqual(section.count('<figure class="project-media">'), 7)
        self.assertEqual(section.count("https://3devrehalisaha.com/"), 2)
        self.assertEqual(section.count("https://mind-ot.com/"), 2)
        self.assertEqual(section.count("https://nextpointtr.com/"), 2)
        self.assertIn("Football Academy Operating System — akademinin ritmi tek yerde.", section)
        # Görev 243: kısa Next Point Monitor metni; masaüstü 3 sütunda son satır ortalanır (yalnız proje ızgarası).
        self.assertIn('<p class="project-description">Tur operatörleri ve acenteler için turizm istihbaratı ve olay '
                      'izleme platformu.</p>', section)
        style = source.split("<style>", 1)[1].split("</style>", 1)[0]
        # Görev 244: proje açıklaması 3 satırda kesilir.
        clamp = style.split(".project-description {", 1)[1].split("}", 1)[0]
        self.assertIn("-webkit-line-clamp: 3;", clamp)
        self.assertIn("line-clamp: 3;", clamp)
        center = style.split("@media (min-width: 1101px) {", 1)[1].split("\n        }\n", 1)[0]
        self.assertRegex(center, r"\.project-grid \{\s*grid-template-columns: repeat\(6, minmax\(0, 1fr\)\);")
        self.assertRegex(center, r"\.project-grid > li \{\s*grid-column: span 2;")
        self.assertRegex(center, r"nth-last-child\(4\):nth-child\(3n \+ 1\),")
        self.assertNotIn("<h3>TRALVID</h3>", section)
        for name in ("Agency", "Hotel", "Tour Operator"):
            card = section.split(f"<h3>TRALVID {name}</h3>", 1)[1].split("</article>", 1)[0]
            self.assertIn('<span class="project-status">Özel pilot</span>', card)
            self.assertNotIn("<a ", card)
        for selector, column in ((":nth-last-child(2):nth-child(3n + 3)", 2), (":nth-last-child(2):nth-child(3n + 1)", 2),
                                 (":last-child:nth-child(3n + 2)", 4)):
            self.assertRegex(center, re.escape(".project-grid > li" + selector) + r" \{\s*grid-column: "
                             + str(column) + " / span 2;")
        self.assertNotRegex(center, r"studio|stops|grid-template-columns: 1fr")
        # Görev 242: nextpointmonitor.com ve fa-os.com DNS'te çözülmüyor → bağlantısız; İŞTEÇ bağlantısız kalır.
        for forbidden in ('href="#"', "isbuyutec.com", "localhost", "tralvid.com", "nextpointmonitor.com",
                          "fa-os.com", "OpenFAOS", "placeholder", "konsept kapak",
                          'project-no-link', 'project-placeholder', 'Doğrulanmış public bağlantı'):
            self.assertNotIn(forbidden, section)
        for asset in (
                "dilek-kutum-brand-1200.webp", "istec-homepage-1200.webp", "mindot-homepage-1200.webp",
                "next-point-tr-homepage-1200.webp", "next-point-monitor-brand-1200.webp",
                "faos-brand-1200.webp", "tralvid-agency-brand-1200.webp", "tralvid-hotel-brand-1200.webp", "tralvid-tour-operator-brand-1200.webp", "3devre-halisaha-brand-1200.webp"):
            self.assertIn(f'images/projects/{asset}', section)
            self.assertEqual(Image.open(REPO / "v2/images/projects" / asset).size, (1200, 675))
        self.assertEqual(sorted(p.name for p in (REPO / "v2/images/projects").iterdir()), sorted(
            ("dilek-kutum-brand-1200.webp", "istec-homepage-1200.webp", "mindot-homepage-1200.webp",
             "next-point-tr-homepage-1200.webp", "next-point-monitor-brand-1200.webp",
             "faos-brand-1200.webp", "tralvid-agency-brand-1200.webp", "tralvid-hotel-brand-1200.webp", "tralvid-tour-operator-brand-1200.webp", "3devre-halisaha-brand-1200.webp")))

    def test_project_images_are_versioned(self):
        """Görev 242: üretilen ana sayfalarda (TR/EN/DE) proje görselleri ?v=<içerik SHA-256[:10]> taşır."""
        self.build()
        tree = self.tree()
        for page in ("index.html", "en/index.html", "de/index.html"):
            html = tree[page].decode("utf-8")
            refs = re.findall(r'src="([^"]*images/projects/([\w-]+\.webp))(\?v=[0-9a-f]+)?"', html)
            self.assertEqual(len(refs), 10, page)
            for _, name, version in refs:
                digest = bp.sha256((REPO / "v2/images/projects" / name).read_bytes())
                self.assertEqual(version, "?v=" + digest[:bp.VERSION_LENGTH], (page, name))
        for locale, page in (("tr", "index.html"), ("en", "en/index.html"), ("de", "de/index.html")):
            messages = json.loads((REPO / f"v2/i18n/{locale}.json").read_text(encoding="utf-8"))
            html = tree[page].decode("utf-8")
            keys = ["projects.halisaha." + key for key in ("link", "image", "category", "description")]
            keys += [f"projects.tralvid.{product}.{key}" for product in ("agency", "hotel", "tourOperator")
                     for key in ("image", "category", "description")]
            for key in keys:
                self.assertIn(messages[key], html, (locale, key))
            # Görev 261: projenin adı "Next Point Monitoring"; "Monitor" tek başına yalnız dosya adında geçer.
            visible = html.replace("next-point-monitor-brand", "")
            self.assertNotRegex(visible, r"Next[ -]Point[ -]Monitor(?!ing)", locale)
            self.assertIn("Next Point Monitoring", html, locale)
        en = tree["en/index.html"].decode("utf-8")
        self.assertIn("<h3>Next Point Monitoring</h3>", en)
        self.assertIn("Tourism intelligence and incident monitoring for tour operators and agencies.", en)  # Görev 244
        self.assertIn("<h3>FAOS</h3>", en)
        self.assertIn("Football Academy Operating System — academy life in one place.", en)
        de = tree["de/index.html"].decode("utf-8")
        self.assertIn("Tourismus-Intelligence und Vorfallmonitoring für Reiseveranstalter und Agenturen.", de)
        self.assertIn("Football Academy Operating System — der Akademiealltag an einem Ort.", de)
        self.assertIn("FAOS-Logo und Markengrafik", de)

    def test_excluded_files_absent(self):
        self.build()
        names = set(self.tree())
        for rel in EXCLUDED:
            self.assertNotIn(rel, names)
        self.assertEqual([n for n in names if "/tools/" in n or n.startswith("tools/")], [])
        self.assertEqual([n for n in names if re.search(r"\.(py|md)$|(^|/)\.", n)], [])
        self.assertNotIn("README.md", names)
        self.assertEqual([n for n in names if "studio_order_core" in n or n.endswith(".mjs")], [])

    def test_output_bytes_identical_to_source(self):
        manifest = self.build()
        tree = self.tree()
        self.assertEqual(len(manifest["files"]), 684)
        self.assertEqual(tree["images/favicon.jpg.jpeg"], (REPO / "images/favicon.jpg.jpeg").read_bytes())
        for entry in manifest["files"]:
            source = (REPO / entry["source"]).read_bytes()
            self.assertEqual(entry["path"], bp.published_path(entry["source"]))
            output = unversioned(tree[entry["path"]]) if entry["path"].endswith(".html") else tree[entry["path"]]
            self.assertEqual(output, source, entry["path"])
            self.assertEqual(bp.sha256(tree[entry["path"]]), entry["sha256"])
        self.assertEqual(unversioned(tree["music/work/index.html"]), (REPO / "v2/music/work/index.html").read_bytes())
        # V1 görselleri ve Perspective aynı adlarla, bayt bayt (kök images/ ile aynı).
        for name in bp.LEGACY_V1_IMAGES:
            self.assertEqual(tree["images/" + name], (REPO / "images" / name).read_bytes(), name)
        for name in ("index.html", "style.css", "script.js"):
            output = tree["perspective/" + name]
            self.assertEqual(unversioned(output) if name.endswith(".html") else output,
                             (REPO / "v2/perspective" / name).read_bytes())

    def test_local_js_css_references_are_versioned(self):
        """Görev 239: üretilen ve kopyalanan her HTML'de yerel .js/.css adresinde ?v=<içerik SHA-256'sının ilk 10 hanesi>."""
        self.build()
        tree = self.tree()
        checked = 0
        for path, data in tree.items():
            if not path.endswith(".html"):
                continue
            for ref in re.findall(r'\b(?:src|href)="([^"]*\.(?:js|css)(?:\?[^"]*)?)"', data.decode("utf-8")):
                if re.match(r"^[a-z]+:", ref):
                    continue
                match = re.fullmatch(r"(.+)\?v=([0-9a-f]{10})", ref)
                self.assertIsNotNone(match, f"{path}: {ref}")
                target = bp.resolve_ref("v2/" + path, match[1])
                self.assertEqual(match[2], bp.sha256(tree[bp.published_path(target)])[:10], f"{path}: {ref}")
                checked += 1
        self.assertGreater(checked, 1000)
        self.assertNotIn("studio/reviews.json", tree)  # yalnız build girdisi

    def test_rendered_pages_in_manifest(self):
        manifest = self.build()
        tree = self.tree()
        self.assertEqual({e["source"] for e in manifest["pages"]}, ALL_PAGES)
        for entry in manifest["pages"]:
            rel = entry["source"]
            self.assertEqual(entry["path"], bp.published_path(rel))
            self.assertEqual(bp.sha256(tree[entry["path"]]), entry["sha256"])
            source = (rel if rel in bp.render_site.TR_PAGES
                      else "v2/index.html" if rel in {"v2/index.html", "v2/en/index.html", "v2/de/index.html"}
                      else "v2/music/index.html" if rel in {"v2/music/index.html", "v2/en/music/index.html",
                                                            "v2/de/music/index.html"}
                      else "v2/studio/index.html" if rel in {"v2/studio/index.html", "v2/en/studio/index.html",
                                                             "v2/de/studio/index.html"}
                      else "v2/privacy/index.html" if rel in {"v2/privacy/index.html", "v2/en/privacy/index.html",
                                                              "v2/de/privacy/index.html"}
                      else "v2/studio/video/index.html" if rel in {"v2/studio/video/index.html",
                                                                   "v2/en/studio/video/index.html",
                                                                   "v2/de/studio/video/index.html"}
                      else "v2/podcast/index.html" if rel in {"v2/podcast/index.html", "v2/en/podcast/index.html",
                                                              "v2/de/podcast/index.html"}
                      else "v2/social/index.html" if rel in {"v2/social/index.html", "v2/en/social/index.html",
                                                            "v2/de/social/index.html"}
                      else "v2/music/work/index.html")
            self.assertEqual((entry["template"], entry["templateSha256"]),
                             (source, bp.sha256((REPO / source).read_bytes())))
            if rel not in bp.RENDERED_PAGES:
                self.assertFalse((REPO / rel).exists(), "statik sayfa kaynakta olmamalı")
            if rel not in SHELLS and rel not in bp.render_site.TR_PAGES:
                work_id = rel[-11:-5]
                locale = rel.split("/")[1]
                locale_prefix = locale + "/" if locale in ("en", "de") else ""
                self.assertIn(f'data-work-id="{work_id}"'.encode(), tree[entry["path"]])
                self.assertIn(f'href="https://unalbuyuksungur-v2.pages.dev/{locale_prefix}music/work/{work_id}"'.encode(),
                              tree[entry["path"]])

    def test_catalog_and_page_references_resolve(self):
        self.build()
        names = set(self.tree())
        self.assertEqual(len(CATALOG["works"]), 82)  # Görev 236: +10 "Yakında" (söz/hikâye yok)
        self.assertEqual(len(CATALOG["recordings"]), 82)
        self.assertEqual(len(CATALOG["covers"]), 82)
        for work in CATALOG["works"]:
            for key in ("lyrics", "story"):
                if work[key]["status"] != "published":
                    continue
                self.assertIn(bp.published_path(bp.MUSIC + work[key]["file"]), names)
        for cover in CATALOG["covers"]:
            for image in cover["webImages"]:
                self.assertIn(bp.published_path(bp.MUSIC + image["path"]), names)
        tree = self.tree()
        for page in ("v2/music/work/index.html", "v2/perspective/index.html", bp.NOT_FOUND, *sorted(ALL_PAGES)):
            parser = bp.Links()
            parser.feed(tree[bp.published_path(page)].decode("utf-8"))
            for ref in parser.refs:
                target = bp.resolve_ref(page, ref)
                if target is not None:
                    self.assertIn(bp.published_path(target), names, f"{page}: {ref}")
        # Ana sayfadaki duyarlı hero adayları (srcset) ve V1 anchor hedefleri.
        home = tree["index.html"].decode("utf-8")
        for width in (800, 1280, 1672):
            self.assertIn(f"images/unal-digital-world-hero-{width}.webp {width}w", home)
        for anchor in ("sosyal", "blog", "satis", "muzik"):
            self.assertEqual(home.count(f'id="{anchor}"'), 1, anchor)

    def test_generated_pages_config(self):
        self.build()
        tree = self.tree()
        self.assertIn(b"X-Robots-Tag: noindex", tree["_headers"])
        self.assertEqual(tree["_headers"], HEADERS_BEFORE)
        redirects = tree["_redirects"].decode("utf-8")
        self.assertNotIn("/v2/  302", redirects)
        for rule in ("/v2    /        301", "/v2/   /        301", "/v2/*  /:splat  301",
                     "/images/og-image.jpg.jpg  /images/og-image.jpg.jpg.jpg  301"):
            self.assertIn(rule, redirects)
        self.assertEqual(tree["robots.txt"], b"User-agent: *\nDisallow: /\n")
        self.assertNotIn("sitemap.xml", tree)

    def test_production_profile(self):
        """Görev 220: ana alan adında noindex yok (yalnız pages.dev), robots/sitemap üretilir, URL'ler köktedir."""
        manifest = self.build(profile="production")
        tree = self.tree()
        self.assertEqual((manifest["profile"], manifest["totalOutputFiles"]), ("production", 966))  # Görev 236: +30 WebP, +30 eser sayfası
        headers = tree["_headers"].decode("utf-8")
        self.assertTrue(headers.startswith(bp.MARKER + "\n"))
        self.assertIn("https://unalbuyuksungur-v2.pages.dev/*\n  X-Robots-Tag: noindex\n", headers)
        self.assertIn("https://:version.unalbuyuksungur-v2.pages.dev/*\n  X-Robots-Tag: noindex\n", headers)
        self.assertEqual(headers.count("X-Robots-Tag"), 2)
        self.assertIn("/*\n  X-Content-Type-Options: nosniff\n", headers)
        self.assertEqual(tree["robots.txt"],
                         b"User-agent: *\nAllow: /\nSitemap: https://unalbuyuksungur.com/sitemap.xml\n")
        sitemap = tree["sitemap.xml"].decode("utf-8")
        self.assertEqual(sitemap.count("<url>"), 3 * (7 + len(CATALOG["works"])))  # Görev 262: + sosyal medya; Görev 231: + gizlilik; 240: + video; 255: + podcast
        for prefix in ("", "en/", "de/"):  # Görev 240: video sayfası 3 dilde sitemap'te
            self.assertIn(f"<loc>https://unalbuyuksungur.com/{prefix}studio/video/</loc>", sitemap)
        self.assertNotIn("/blog/", sitemap)  # Görev 222: /blog/ noindex
        self.assertIn(b'<meta name="robots" content="noindex, follow">', tree["blog/index.html"])
        for slug in bp.render_site.BLOG_POSTS:
            self.assertNotIn(f"/blog/{slug}/", sitemap)
        self.assertNotIn("/yasal/", sitemap)  # Görev 226: taslak yasal metinler noindex, sitemap dışı
        for slug in bp.render_site.LEGAL_PAGES:
            self.assertIn(b'<meta name="robots" content="noindex, follow">', tree[f"yasal/{slug}/index.html"])  # canonical'ı Blogspot'a veren yazılar sitemap'te yok
        self.assertIn("<loc>https://unalbuyuksungur.com/en/music/work/w-0001</loc>", sitemap)
        self.assertIn('hreflang="x-default" href="https://unalbuyuksungur.com/studio/"', sitemap)
        self.assertNotIn("/v2/", sitemap)
        for name, data in tree.items():
            if name.endswith((".html", ".xml", ".txt")):
                self.assertNotIn(b"pages.dev", data if name != "_headers" else b"", name)
        self.assertIn(b'<link rel="canonical" href="https://unalbuyuksungur.com/">', tree["index.html"])

    def test_root_publication_guards(self):
        """Görev 220: kök-mutlak bağlantı yalnız 404.html'de; V1 görselleri onaylı ve değişmemiş olmalı."""
        page = self.root / "v2/music/index.html"
        original = page.read_bytes()
        page.write_bytes(original.replace(b"</body>", b'<a href="/studio/">x</a></body>', 1))
        self.assert_fails("[REF-ABSOLUTE]")
        page.write_bytes(original)
        legacy = self.root / bp.LEGACY_IMAGES
        (legacy / "yeni.jpg").write_bytes(b"x")
        self.assert_fails("[SRC-UNEXPECTED]")
        (legacy / "yeni.jpg").unlink()
        image = legacy / "biliyorum.jpg"
        data = image.read_bytes()
        image.write_bytes(data + b"x")
        self.assert_fails("[HASH-EXPECTED]")
        image.write_bytes(data)
        favicon = self.root / "v2/images/favicon.jpg.jpeg"
        favicon.write_bytes(favicon.read_bytes() + b"x")
        self.assert_fails("[OUT-COLLISION]")

    def test_deterministic_and_replaces_previous_output(self):
        first = self.build()
        (self.root / "_site" / "stale.txt").write_text("eski", encoding="utf-8")
        second = self.build()
        self.assertEqual(first["packageDigest"], second["packageDigest"])
        self.assertNotIn("stale.txt", self.tree())

    # --- Başarısızlık durumları ---

    def test_missing_source_stops_build(self):
        (self.root / "v2/music/images/c-0001-400.webp").unlink()
        self.assert_fails("[SRC-MISSING]")
        self.assertFalse((self.root / "_site").exists())

    def test_webp_hash_mismatch_stops_build(self):
        path = self.root / "v2/music/images/c-0002-800.webp"
        data = bytearray(path.read_bytes())
        data[-1] ^= 0xFF
        path.write_bytes(bytes(data))
        self.assert_fails("[HASH-EXPECTED]")

    def test_content_hash_mismatch_stops_build(self):
        path = self.root / "v2/music/content/lyrics/w-0003.txt"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assert_fails("[HASH-EXPECTED]")

    def test_unexpected_files_rejected(self):
        for rel in ("v2/music/images/c-0099-400.webp", "v2/music/content/stories/x-0001.txt"):
            with self.subTest(rel=rel):
                extra = self.root / rel
                extra.write_bytes(b"x")
                self.assert_fails("[SRC-UNEXPECTED]")
                extra.unlink()
        retired = self.root / "v2/music/content/lyrics/r-0058.txt"
        retired.write_bytes(retired.read_bytes() + b" ")
        self.assert_fails("[SRC-UNEXPECTED]")

    def test_path_traversal_rejected(self):
        drive = "C" + ":/Windows/win.ini"  # parçalardan kurulur (test_public_source sürücü yolu kalıbı)
        for rel in ("v2/../index.html", "v2/music/../../.gitignore", "/etc/passwd", drive,
                    "v2\\music\\catalog.js", "index.html", "v2//music/catalog.js", "v2/./music/catalog.js"):
            with self.subTest(rel=rel), self.assertRaises(bp.BuildError):
                bp.checked_source(self.root.resolve(), rel)
        cases = [("works", 0, "lyrics", "content/lyrics/../../tools/validate_catalog.py"),
                 ("works", 1, "story", "../data/README.md"),
                 ("covers", 0, "webImages", "../tools/validate_catalog.py")]
        original = (self.root / bp.CATALOG).read_bytes()
        for section, index, key, bad in cases:
            with self.subTest(bad=bad):
                catalog = json.loads(original)
                if key == "webImages":
                    catalog[section][index][key][0]["path"] = bad
                else:
                    catalog[section][index][key]["file"] = bad
                (self.root / bp.CATALOG).write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
                self.assert_fails("[CAT-")
        catalog = json.loads(original)
        catalog["$schema"] = "../README.md"
        (self.root / bp.CATALOG).write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        self.assert_fails("[CAT-SCHEMA]")

    def test_symlink_escape_rejected(self):
        # Dosya bağı: içerik aynı olsa bile depo dışını gösteren bağ kabul edilmez.
        target = self.root / "v2/music/images/c-0003-400.webp"
        secret = self.outside / "c-0003-400.webp"
        shutil.copyfile(target, secret)
        target.unlink()
        try:
            os.symlink(secret, target)
        except OSError as exc:
            self.skipTest(f"sembolik bağ oluşturulamadı: {exc}")
        self.assert_fails("[SRC-LINK]")
        target.unlink()
        shutil.copyfile(secret, target)
        # Klasör bağı: content/stories depo dışındaki bir kopyayı gösteriyor.
        stories = self.root / "v2/music/content/stories"
        shutil.copytree(stories, self.outside / "stories")
        shutil.rmtree(stories)
        os.symlink(self.outside / "stories", stories, target_is_directory=True)
        self.assert_fails("[SRC-LINK]")

    @unittest.skipUnless(os.name == "nt", "junction yalnızca Windows'ta")
    def test_junction_escape_rejected(self):
        images = self.root / "v2/music/images"
        shutil.copytree(images, self.outside / "images")
        shutil.rmtree(images)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(images), str(self.outside / "images")],
                                capture_output=True)
        if result.returncode != 0:
            self.skipTest("junction oluşturulamadı")
        self.assert_fails("[SRC-LINK]")

    def test_unsafe_output_paths_rejected(self):
        for out in (".", "v2", "v2/music/_site", ".git", "../_site", str(self.outside / "_site"), "images"):
            with self.subTest(out=out):
                self.assert_fails("[OUT-PATH]", out=out)
        foreign = self.root / "notes"
        foreign.mkdir()
        (foreign / "keep.txt").write_text("kullanıcı dosyası", encoding="utf-8")
        self.assert_fails("[OUT-FOREIGN]", out="notes")
        self.assertEqual((foreign / "keep.txt").read_text(encoding="utf-8"), "kullanıcı dosyası")

    def test_failed_build_keeps_previous_output(self):
        good = self.build()
        before = self.tree()
        (self.root / "v2/music/content/stories/w-0004.txt").unlink()
        self.assert_fails("[SRC-MISSING]")
        self.assertEqual(self.tree(), before)
        self.assertEqual(bp.sha256("".join(f"{p}  {bp.sha256(before[p])}\n" for p in sorted(before)
                                           if p not in bp.generated("preview", {})).encode("utf-8")),
                         good["packageDigest"])

    def test_expect_count_mismatch_stops_build(self):
        self.assert_fails("[OUT-COUNT]", expect_count=343)
        self.assertFalse((self.root / "_site").exists())

    def test_render_errors_stop_build_and_keep_output(self):
        self.build()
        before = self.tree()
        original = (self.root / bp.CATALOG).read_bytes()
        catalog = json.loads(original)
        catalog["works"][1]["title"] = catalog["works"][0]["title"]
        (self.root / bp.CATALOG).write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        self.assert_fails("[SEO-DUP]")
        self.assertEqual(self.tree(), before)
        (self.root / bp.CATALOG).write_bytes(original)
        template = self.root / "v2/music/work/index.html"
        template.write_bytes(template.read_bytes().replace(b"<title>", b"<title>A</title><title>", 1))
        self.assert_fails("[SEO-TEMPLATE]")
        self.assertEqual(self.tree(), before)

    def test_cli_exit_codes(self):
        run = [sys.executable, "-I", str(SCRIPT), "--root", str(self.root), "--out", "_site"]
        ok = subprocess.run(run + ["--expect-count", "962"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("684/684", ok.stdout)
        self.assertIn("üretilen sayfa 278 (preview)", ok.stdout)
        manifest = json.loads((self.root / "_site-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["totalOutputFiles"], 965)
        bad = subprocess.run(run + ["--profile", "staging"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(bad.returncode, 2)  # argparse: geçersiz profil seçimi
        (self.root / "v2/music/catalog.css").unlink()
        failed = subprocess.run(run, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("BUILD FAILED", failed.stderr)
        self.assertTrue((self.root / "_site/music/catalog.css").is_file(), "önceki çıktı korunmalı")


if __name__ == "__main__":
    unittest.main(verbosity=2)
