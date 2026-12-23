#!/usr/bin/env python3
"""Görev 263: /social/ kart hizası — üretilen sayfalar başsız Chrome'da ölçülür (Node ve Chrome yoksa atlanır)."""

import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_publication  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
CHROME = next((p for p in (os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("chromium"),
                           os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
                           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
               if p and Path(p).is_file()), None)

# Görünür kartları satırlara ayırır; her satırda üst kenar farkları, her kartta düğme-alt kenar boşluğu.
MEASURE = """(() => {
  const cards = [...document.querySelectorAll('.social-grid > li:not([hidden])')];
  const box = (card, name) => card.querySelector(name).getBoundingClientRect();
  const rows = new Map();
  cards.forEach(c => { const y = Math.round(c.getBoundingClientRect().top); rows.set(y, (rows.get(y) || []).concat(c)); });
  const spread = list => Math.max(...list) - Math.min(...list);
  const worst = name => Math.max(...[...rows.values()].map(row => spread(row.map(c => box(c, name).top))));
  const gaps = cards.map(c => c.querySelector('.phone').getBoundingClientRect().bottom - box(c, '.phone-cta').bottom);
  return { cards: cards.length, columns: Math.max(...[...rows.values()].map(r => r.length)),
    button: worst('.phone-cta'), name: worst('.phone-name'), info: worst('.phone-info'),
    height: Math.max(...[...rows.values()].map(row => spread(row.map(c => box(c, '.phone').height)))),
    gapSpread: spread(gaps), outside: Math.min(...gaps) < 0,
    region: spread(cards.map(c => box(c, '.phone-shot').height / box(c, '.phone-shot').width)),
    cut: cards.filter(c => { const i = c.querySelector('.phone-shot img');
      return !i.complete || !i.naturalWidth || getComputedStyle(i).objectFit !== 'contain'; }).length };
})()"""

DRIVER = r"""
const { spawn } = require("child_process");
const [chrome, profile, expression, jobs] = process.argv.slice(1);
const browser = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile,
  "--no-first-run", "--disable-extensions", "--hide-scrollbars", "about:blank"]);
(async () => {
  const port = await new Promise(done => browser.stderr.on("data", d => {
    const found = String(d).match(/ws:\/\/127\.0\.0\.1:(\d+)/); if (found) done(found[1]); }));
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page");
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(done => socket.addEventListener("open", done));
  let id = 0; const waiting = new Map();
  socket.addEventListener("message", e => { const m = JSON.parse(e.data); if (m.id) waiting.get(m.id)(m.result); });
  const send = (method, params = {}) => new Promise(done => { waiting.set(++id, done);
    socket.send(JSON.stringify({ id, method, params })); });
  const results = [];
  for (const [url, width] of JSON.parse(jobs)) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 6000, deviceScaleFactor: 1, mobile: width < 700 });
    await send("Page.navigate", { url });
    await new Promise(done => setTimeout(done, 1500));
    const answer = await send("Runtime.evaluate", { expression, returnByValue: true });
    results.push(answer.result.value);
  }
  console.log(JSON.stringify(results));
  browser.kill(); process.exit(0);
})();
"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class QuietServer(http.server.ThreadingHTTPServer):
    def handle_error(self, *_args):  # tarayıcı kapanırken yarım kalan bağlantılar
        pass


@unittest.skipUnless(CHROME and shutil.which("node"), "Chrome ve Node gerekir")
class SocialLayoutTests(unittest.TestCase):
    def test_cards_line_up_at_every_width(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            site = Path(tmp) / "site"
            catalog = json.loads((ROOT / build_publication.CATALOG).read_text(encoding="utf-8"))
            files = build_publication.plan(ROOT, catalog)
            pages = build_publication.render(ROOT, catalog, files, "preview")[0]
            for rel in list(files) + list(pages):
                target = site / build_publication.published_path(rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(pages[rel] if rel in pages else (ROOT / rel).read_bytes())
            server = QuietServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_address[1]}/"
            jobs = [(base + prefix + "social/" + query, width) for prefix in ("", "en/", "de/")
                    for width in (1440, 1100, 900, 375) for query in ("", "?platform=youtube")]
            try:
                out = subprocess.run(["node", "-e", DRIVER, CHROME, str(Path(tmp) / "profile"), MEASURE,
                                      json.dumps(jobs)], capture_output=True, text=True, encoding="utf-8",
                                     check=True, timeout=180).stdout
            finally:
                server.shutdown()
                server.server_close()
        columns = {1440: 5, 1100: 4, 900: 3, 375: 1}
        for (url, width), result in zip(jobs, json.loads(out)):
            with self.subTest(url=url.split("/", 3)[3], width=width):
                self.assertEqual((result["cards"], result["columns"]),
                                 (6 if "platform" in url else 19, columns[width]))
                for key in ("button", "name", "info", "height", "gapSpread"):
                    self.assertLessEqual(result[key], 1, key)
                self.assertLess(result["region"], 0.01)
                self.assertEqual((result["outside"], result["cut"]), (False, 0))


if __name__ == "__main__":
    unittest.main()
