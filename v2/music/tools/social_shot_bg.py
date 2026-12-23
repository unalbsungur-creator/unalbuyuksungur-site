#!/usr/bin/env python3
"""Görev 263: her sosyal medya görüntüsünün en alt satırındaki baskın rengi accounts.json'a shotBg olarak yazar.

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


def main():
    accounts = json.loads(ACCOUNTS.read_text(encoding="utf-8"))
    result = []
    for account in accounts:
        color = bottom_color(SOCIAL / account["shot"][-1]["path"]) if account["shot"] else None
        ordered = {}
        for key, value in account.items():
            if key != "shotBg":
                ordered[key] = value
            if key == "shot":
                ordered["shotBg"] = color
        result.append(ordered)
        print(account["id"], color)
    ACCOUNTS.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
