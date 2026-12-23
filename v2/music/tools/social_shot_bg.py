#!/usr/bin/env python3
"""Görev 263: her sosyal medya görüntüsünün en alt satırındaki baskın rengi accounts.json'a shotBg olarak yazar.
Alt satır yatay renk geçişliyse (telefon YouTube görüntüleri) dolgu için 9 durak da shotEdge'e yazılır.

Görüntü değişince çalıştırılır (Pillow gerekir; Cloudflare build'i yalnız veriyi okur):
    python v2/music/tools/social_shot_bg.py
"""

import json
from collections import Counter
from pathlib import Path

from PIL import Image

SOCIAL = Path(__file__).resolve().parents[2] / "social"
ACCOUNTS = SOCIAL / "data/accounts.json"


def bottom_color(path):
    """En alt piksel satırında yakın tonlar 8'lik kovalarda toplanır; en kalabalık kovanın ortalaması döner."""
    with Image.open(path) as picture:
        image = picture.convert("RGB")
        row = [image.getpixel((x, image.height - 1)) for x in range(image.width)]
    key = lambda pixel: tuple(channel // 8 for channel in pixel)
    top = Counter(map(key, row)).most_common(1)[0][0]
    chosen = [pixel for pixel in row if key(pixel) == top]
    return "#" + "".join(f"{round(sum(c) / len(chosen)):02x}" for c in zip(*chosen))


def bottom_edge(path, color):
    """Alt satır boyunca 9 durak (her biri çevresinin ortancası). Hepsi baskın renge 2 birimden yakınsa None."""
    with Image.open(path) as picture:
        image = picture.convert("RGB")
        row = [image.getpixel((x, image.height - 1)) for x in range(image.width)]
    reach = len(row) // 32
    stops = []
    for step in range(9):
        centre = round(step * (len(row) - 1) / 8)
        window = row[max(0, centre - reach):centre + reach + 1]
        stops.append([sorted(channel)[len(window) // 2] for channel in zip(*window)])
    base = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    if max(abs(a - b) for stop in stops for a, b in zip(stop, base)) <= 2:
        return None
    return ["#" + "".join(f"{c:02x}" for c in stop) for stop in stops]


def main():
    accounts = json.loads(ACCOUNTS.read_text(encoding="utf-8"))
    result = []
    for account in accounts:
        color = bottom_color(SOCIAL / account["shot"][-1]["path"]) if account["shot"] else None
        edge = bottom_edge(SOCIAL / account["shot"][-1]["path"], color) if color else None
        ordered = {}
        for key, value in account.items():
            if key not in ("shotBg", "shotEdge"):
                ordered[key] = value
            if key == "shot":
                ordered["shotBg"] = color
                ordered["shotEdge"] = edge
        result.append(ordered)
        print(account["id"], color, edge or "")
    ACCOUNTS.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
