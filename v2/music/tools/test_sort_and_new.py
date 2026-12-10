#!/usr/bin/env python3
"""Görev 253: addedAt, sıralama, "YENİ" süresi ve ana sayfa yeni şarkı şeridi.

JavaScript kuralları gerçek dosyalar (freshness.js, new-song.js) Node ile çalıştırılarak sınanır; Node gerekir.
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_site  # noqa: E402
import validate_catalog  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
CATALOG = json.loads((ROOT / "v2/music/data/catalog.json").read_text(encoding="utf-8"))
FRESHNESS = (ROOT / "v2/music/freshness.js").as_posix()
NEW_SONG = (ROOT / "v2/new-song.js").as_posix()

# new-song.js'i sahte bir sayfada çalıştırır: girdi {today, stored, broken, close} -> {hidden, saved}
BANNER = """
const fs = require("fs"), fresh = require(%s);
const input = JSON.parse(process.argv[1]);
let click = null, saved = null;
const bar = { hidden: true, getAttribute: n => ({ "data-added": "2026-12-10", "data-works": "w-0082" })[n],
              querySelector: () => ({ addEventListener: (_, f) => { click = f; } }) };
global.document = { getElementById: () => bar };
global.window = { UNAL_FRESH: { isNew: a => fresh.isNew(a, new Date(input.today + "T12:00:00")) }, localStorage: {
    getItem: () => { if (input.broken) throw new Error("kapali"); return input.stored || null; },
    setItem: (_, v) => { if (input.broken) throw new Error("kapali"); saved = v; } } };
eval(fs.readFileSync(%s, "utf8"));
if (input.close && click) click();
console.log(JSON.stringify({ hidden: bar.hidden, saved }));
""" % (json.dumps(FRESHNESS), json.dumps(NEW_SONG))


def node(script, argument=None):
    command = ["node", "-e", script] + ([json.dumps(argument)] if argument is not None else [])
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(result.stdout)


def sort(works, mode, locale="tr"):
    script = ("const f = require(%s); const i = JSON.parse(process.argv[1]);"
              "console.log(JSON.stringify(f.sortWorks(i.works, i.mode, i.locale).map(w => w.title)));"
              % json.dumps(FRESHNESS))
    keep = [{k: w.get(k) for k in ("id", "title", "addedAt")} for w in works]
    return node(script, {"works": keep, "mode": mode, "locale": locale})


def home(catalog, locale="tr"):
    sources = {rel: (ROOT / rel).read_bytes() for rel in
               ("v2/i18n/config.json", "v2/i18n/tr.json", "v2/i18n/en.json", "v2/i18n/de.json")}
    config, messages = render_site.load_messages(sources.__getitem__)
    text = (ROOT / "v2/index.html").read_text(encoding="utf-8")
    return render_site.render_page(text, locale, "home", messages, config, catalog=catalog).decode("utf-8")


class AddedAtTests(unittest.TestCase):
    def test_every_work_has_a_valid_date(self):
        works = {w["id"]: w for w in CATALOG["works"]}
        self.assertEqual(validate_catalog.added_at_problems(works), [])
        for bad in (None, "", "2026-13-01", "2026-02-30", "10.12.2026"):
            self.assertEqual(len(validate_catalog.added_at_problems({"w-0001": {"addedAt": bad}})), 1, bad)


@unittest.skipUnless(shutil.which("node"), "Node gerekir")
class SortAndNewTests(unittest.TestCase):
    def test_default_order_is_newest_first(self):
        self.assertEqual(sort(CATALOG["works"], "yeni")[:4],
                         ["Telve", "Next Point TR (English)", "Next Point TR (Deutsch)", "Gıybet"])

    def test_alphabetical_order_follows_the_page_language(self):
        letters = ["Zeytin", "Ümit", "Uzak", "Şarkı", "Sen", "Ömür", "Oda", "İz", "Islık", "Ğ", "Gece", "Çay", "Can"]
        works = [{"id": f"w-{n:04d}", "title": t} for n, t in enumerate(letters)]
        expected = ["Can", "Çay", "Gece", "Ğ", "Islık", "İz", "Oda", "Ömür", "Sen", "Şarkı", "Uzak", "Ümit", "Zeytin"]
        self.assertEqual(sort(works, "az"), expected)
        self.assertEqual(sort(works, "za"), expected[::-1])
        self.assertEqual(sort(CATALOG["works"], "az")[0], "Ağlama")

    def test_new_badge_lasts_thirty_days(self):
        script = ("const f = require(%s); console.log(JSON.stringify(['2026-12-10','2027-01-09','2027-01-10']"
                  ".map(d => f.isNew('2026-12-10', new Date(d + 'T12:00:00'))).concat(f.isNew(undefined))));"
                  % json.dumps(FRESHNESS))
        self.assertEqual(node(script), [True, True, False, False])

    def test_banner_visibility_and_dismissal(self):
        run = lambda **kw: node(BANNER, {"today": "2026-12-10", **kw})
        self.assertEqual(run(), {"hidden": False, "saved": None})
        self.assertTrue(run(today="2027-01-10")["hidden"])  # 30 günden eski
        self.assertEqual(run(close=True), {"hidden": True, "saved": "w-0082"})
        self.assertTrue(run(stored="w-0082")["hidden"])
        self.assertFalse(run(stored="w-0081")["hidden"])  # yeni eser eklenince geri gelir
        self.assertFalse(run(broken=True)["hidden"])


class HomeBannerTests(unittest.TestCase):
    def test_banner_shows_the_newest_work_in_three_languages(self):
        for locale, label, listen in (("tr", "Yeni şarkı:", "· Dinle →"), ("en", "New song:", "· Listen →"),
                                      ("de", "Neuer Song:", "· Anhören →")):
            page = home(CATALOG, locale)
            self.assertIn('id="new-song" data-added="2026-12-10" data-works="w-0082" hidden>', page, locale)
            self.assertIn(f'role="status"><a href="music/work/w-0082.html"><span class="new-song-label">{label}</span> '
                          f'<span class="new-song-title" lang="tr">Telve</span> '
                          f'<span class="new-song-cta">{listen}</span>', page, locale)

    def test_several_works_on_the_same_day_link_to_the_catalog(self):
        catalog = json.loads(json.dumps(CATALOG))
        catalog["works"][0]["addedAt"] = "2026-12-10"
        page = home(catalog)
        self.assertIn('data-works="w-0001,w-0082"', page)
        self.assertIn('<a href="music/#katalog"><span class="new-song-label">Yeni şarkılar:</span> '
                      '<span class="new-song-title">Ağlama, Telve</span>', page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
