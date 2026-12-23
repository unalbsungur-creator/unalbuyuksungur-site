"""Render locale-prefixed V2 shells and work pages from shared, validated UI messages.

Turkish source pages stay authoritative. All generated pages live only in the publication
package; catalog records, lyrics, stories, covers and media are never rewritten.
"""

import datetime
import html
import json
import posixpath
import re

import render_pages

ROOT = "v2/"
# Görev 220: TR/EN/DE kabuk sayfalarının canonical, hreflang, Open Graph ve Twitter etiketleri build sırasında
# profile göre üretilir; kaynak sayfalar bu etiketleri taşımaz. og:image, hero görselinin 1200×630 türevidir.
# Görev 231: gizlilik sayfası TR/EN/DE kabuk sayfasıdır (önceden yalnız TR + sabit EN/DE özet bölümleri).
# Görev 240: video klip sayfası (stüdyo alt sayfası) TR/EN/DE kabuk sayfasıdır.
SHELL_ROUTES = {"home": "", "catalog": "music/", "studio": "studio/", "privacy": "privacy/", "video": "studio/video/",
                "podcast": "podcast/", "social": "social/"}
OG_IMAGE = {"path": "images/og/unal-digital-world-og-1200x630.jpg", "type": "image/jpeg",
            "width": "1200", "height": "630"}
SEO_TAG = re.compile(r'<link rel="(canonical|alternate)"|<meta (property="og:(?!locale")|name="twitter:)')
# Görev 221: yalnız Türkçe sayfalar (blog; gizlilik Görev 231 ile üç dilli oldu). EN/DE karşılıkları yoktur; hreflang üretilmez.
# Blog yazı sayfalarının canonical'ı Blogspot'taki orijinal adrestir (sitemap'e girmez).
BLOG_POSTS = {
    "yapay-zeka-ile-uretildi-diye-degersiz-mi": "https://unalbsungur.blogspot.com/2026/05/yapay-zeka-ile-uretildi-diye-degersiz-mi.html",
    "2026-yazinda-turkiye-turizmi": "https://unalbsungur.blogspot.com/2026/05/2026-yaznda-turkiye-turizmi-ezberler.html",
    "ne-yapayim": "https://unalbsungur.blogspot.com/2026/04/ne-yapaym.html",
}
# Görev 224: ana sayfa Müzik vitrininde öne çıkan eserler (eser kimliğiyle; sıra korunur).
FEATURED_WORKS = ("w-0023", "w-0013", "w-0014", "w-0016")  # Çat Çat Çat, Benimle Yaşlanacaktın, Biliyorum, Bir Kedim Var
# Görev 239: stüdyo "Örnek dinle" eserleri — başlık ve koleksiyon slug'ıyla bulunur (sıra korunur). Bulunamazsa build durur.
STUDIO_SAMPLES = (("Bugün Benim Doğum Günüm", "ozel-gun-sarkilari"), ("Mutlu Yıllar", "ozel-gun-sarkilari"),
                  ("Koç", "burc-serisi"), ("Boğa", "burc-serisi"))
# Görev 240: video sayfası "Örnek klipler" — 12 Burç koleksiyonundan YouTube videosu olan eserler (video zorunlu).
VIDEO_SAMPLES = (("Koç", "burc-serisi"), ("Boğa", "burc-serisi"), ("İkizler", "burc-serisi"), ("Yengeç", "burc-serisi"))
SAMPLE_LINKS = (("spotify", "music.spotifyListen"), ("appleMusic", "music.appleListen"),
                ("youtubeMusic", "music.youtubeMusicListen"), ("youtube", "music.youtubeListen"))
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
# Görev 241: kapak görseli adresleri içerik sürümlüdür: ?v=<webImages.sha256'nın ilk 12 hanesi>. catalog.js/work.js
# imageUrl() ve eser sayfası og:image (render_pages) ile aynı kural; görsel değişmezse parametre de değişmez.
COVER_VERSION_LENGTH = 12
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


def cover_url(prefix, item):
    """Görev 241: <prefix>music/images/c-NNNN-W.webp?v=<sha12> — eksik/bozuk SHA build'i durdurur."""
    digest = item.get("sha256")
    if not isinstance(digest, str) or not SHA256_HEX.fullmatch(digest):
        raise LocaleError(f"[COVER-VERSION] {item.get('path')!r}: geçerli sha256 yok")
    return f"{prefix}music/{item['path']}?v={digest[:COVER_VERSION_LENGTH]}"
# Görev 239: stüdyo "Yorumlar" — kaynak v2/studio/reviews.json (dizi). Boşsa bölüm hiç üretilmez.
REVIEWS = "v2/studio/reviews.json"
REVIEW_NAME = re.compile(r"^[^\s<>&\d][^<>&\d]{0,40}\s[A-ZÇĞİÖŞÜ]\.$")  # ad + soyadın baş harfi: "Ayşe K."
REVIEW_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
# Görev 255: podcast bölümleri (CASTHINK) — sayfaya build sırasında işlenir; dosya ayrıca yayımlanmaz.
PODCASTS = "v2/podcast/data/podcasts.json"
PODCAST_ID = re.compile(r"^p-\d{4}$")
PODCAST_SUMMARY_MAX = 220
# Görev 256: seri sırası burada belirlenir: (anahtar, her dilde gösterilen ad, adın dili).
PODCAST_SERIES = (("hicbir-sey", "Hiçbir Şey Göründüğü Gibi Değildir", "tr"),
                  ("hayata-olumlu-bak", "Hayata Olumlu Bak", "tr"),
                  ("mizah", "Mizah", "tr"),
                  ("mevlana", "Mevlana", "tr"),
                  ("turizm-anilari", "Turizm Anıları", "tr"),
                  ("tourismus-stories", "Tourismus Stories", "de"),
                  ("bir-kedi-gordum", "Bir Kedi Gördüm", "tr"),
                  ("almanca-rehberim", "Almanca Rehberim", "tr"),
                  ("roportaj", "Bir Sohbet Bir İnsan (Röportaj)", "tr"),
                  ("metaverse", "Metaverse", "tr"))
TR_PAGES = {"v2/blog/index.html": ("blog/", None)}
TR_PAGES.update({f"v2/blog/{slug}/index.html": (f"blog/{slug}/", url) for slug, url in BLOG_POSTS.items()})
# Görev 226: taslak yasal metinler — yalnız TR, kaynakta noindex, sitemap'e girmez (yalnız önizleme).
LEGAL_PAGES = ("on-bilgilendirme", "mesafeli-satis", "hizmet-kosullari", "iade", "kvkk")
TR_PAGES.update({f"v2/yasal/{slug}/index.html": (f"yasal/{slug}/", None) for slug in LEGAL_PAGES})
# Görev 232: STÜDYO SİPARİŞ ANAHTARI — tek yer burasıdır. False iken build, stüdyo sayfasındaki dört Shopier
# bağlantısını "Çok yakında" etiketli pasif butonlara çevirir (üretilen HTML'de shopier.com geçmez), paket kartlarının
# üstüne "Siparişler çok yakında açılıyor" notunu ekler ve sayfadaki yasal metin bağlantılarını gizler (/yasal/...
# sayfaları noindex olarak doğrudan adresle erişilebilir kalır). True iken kaynak sayfa olduğu gibi yayınlanır.
STUDIO_ORDERS_OPEN = True
# Görev 240: VİDEO SİPARİŞ ANAHTARI — video sayfası (studio/video/) için aynı mantık: False iken üç Shopier bağlantısı
# "Çok yakında" etiketli pasif butona döner (shopier.com geçmez), not eklenir, yasal metin bağlantısı gizlenir.
VIDEO_ORDERS_OPEN = True
BUY_LINK = re.compile(r'<a class="(?P<cls>studio-buy-button|studio-buy-weekend)" href="https://www\.shopier\.com/[^"]*"'
                      r'\s+target="_blank"\s+rel="noopener noreferrer"\s+(?P<desc>aria-describedby="[^"]*")'
                      r'\s+data-purchase-link="\w+">[^<]*</a>')
BUY_SOON = {"studio-buy-button": "Çok yakında", "studio-buy-weekend": "Hafta Sonu Teslim · Çok yakında"}
LEGAL_FOOTER_LINK = re.compile(r' · <a class="footer-privacy"\s+href="[^"]*yasal/hizmet-kosullari/">[^<]*</a>')
LEGAL_LINK = re.compile(r'<a href="[^"]*yasal/[^"]*">([^<]*)</a>')
# Görev 226: stüdyo SSS'si (details/summary); TR sayfaya FAQPage JSON-LD bu öğelerden üretilir.
FAQ_ITEM = re.compile(r'<details class="faq-item">\s*<summary>(.*?)</summary>\s*'
                      r'<div class="faq-answer">(.*?)</div>\s*</details>', re.S)
SRCSET_ATTRIBUTE = re.compile(r'\b(?P<name>srcset|imagesrcset)="(?P<value>[^"]*)"')
SURFACES = {
    "home": ("v2/index.html", "index.html"),
    "catalog": ("v2/music/index.html", "music/index.html"),
    "work": ("v2/music/work/index.html", "music/work/index.html"),
    "studio": ("v2/studio/index.html", "studio/index.html"),
    "privacy": ("v2/privacy/index.html", "privacy/index.html"),
    "video": ("v2/studio/video/index.html", "studio/video/index.html"),
    "podcast": ("v2/podcast/index.html", "podcast/index.html"),
    "social": ("v2/social/index.html", "social/index.html"),
}
TEXT_NODE = re.compile(r">([^<>]+)<")
ATTRIBUTE = re.compile(r'\b(?P<name>aria-label|data-external-label|alt|placeholder)="(?P<value>[^"]*)"')
ASSET_ATTRIBUTE = re.compile(r'\b(?P<name>src|href)="(?P<value>[^"]*)"')
SELECTOR = re.compile(r'(<a data-locale="(?P<locale>tr|en|de)" href=")[^"]*"')
WORK_ID = re.compile(r"^w-\d{4}$")


class LocaleError(ValueError):
    pass


def load_messages(read):
    config = json.loads(read("v2/i18n/config.json").decode("utf-8"))
    if config.get("default") != "tr" or config.get("locales") != ["tr", "en", "de"] \
            or config.get("ogLocales") != {"tr": "tr_TR", "en": "en_US", "de": "de_DE"}:
        raise LocaleError("[I18N-CONFIG] only TR/EN/DE with Turkish fallback are supported")
    messages = {locale: json.loads(read(f"v2/i18n/{locale}.json").decode("utf-8"))
                for locale in config["locales"]}
    source = messages["tr"]
    if not isinstance(source, dict) or len(source) != len(set(source.values())):
        raise LocaleError("[I18N-KEYS] Turkish source values must be unique for controlled rendering")
    for locale, entries in messages.items():
        if set(entries) != set(source) or any(not isinstance(v, str) or not v.strip() for v in entries.values()):
            raise LocaleError(f"[I18N-KEYS] {locale}: missing, extra or blank translation")
    return config, messages


def lookup(messages, locale, key):
    """Defensive Turkish fallback for missing runtime/editorial translations."""
    return messages.get(locale, {}).get(key) or messages["tr"][key]


def localize_text(text, locale, messages):
    source = {v: key for key, v in messages["tr"].items()}

    def translated(value):
        raw = html.unescape(value)
        match = re.fullmatch(r"(\s*)(.*?)(\s*)", raw, re.DOTALL)
        normalized = " ".join(match.group(2).split())
        key = source.get(normalized)
        if key is None:
            return value
        value = lookup(messages, locale, key)
        # Görev 226: noktalama ile başlayan çeviri (ör. bağlantıdan sonra ".") önündeki boşluğu almaz.
        lead = "" if value[:1] in ".,;:!?" else match.group(1)
        return lead + html.escape(value, quote=False) + match.group(3)

    text = TEXT_NODE.sub(lambda m: ">" + translated(m.group(1)) + "<", text)
    return ATTRIBUTE.sub(lambda m: m.group("name") + '="' +
                         html.escape(html.unescape(translated(m.group("value"))), quote=True) + '"', text)


def locale_url(locale, route, profile):
    return render_pages.profile_base(profile) + (locale + "/" if locale != "tr" else "") + route


def alternates(route, profile):
    links = [(locale, locale_url(locale, route, profile)) for locale in ("tr", "en", "de")]
    links.append(("x-default", locale_url("tr", route, profile)))
    return "\n".join('    <link rel="alternate" hreflang="' + locale + '" href="' + url + '">' for locale, url in links)


def shell_seo(text, locale, surface, profile, config):
    """Canonical, hreflang (x-default = TR), Open Graph and Twitter tags of a TR/EN/DE shell page."""
    url = locale_url(locale, SHELL_ROUTES[surface], profile)
    return seo_block(text, url, profile, alternates(SHELL_ROUTES[surface], profile))


def tr_page_seo(text, rel, profile):
    """Görev 221: Turkish-only page; canonical is the page itself or, for blog posts, the original Blogspot URL."""
    route, canonical = TR_PAGES[rel]
    # Görev 222: blog yazıları og:type=article.
    return seo_block(text, canonical or locale_url("tr", route, profile), profile, None,
                     "article" if canonical else "website")


def seo_block(text, url, profile, alternate_links, og_type="website"):
    if SEO_TAG.search(text):
        raise LocaleError("[SEO-SHELL] source page already carries canonical/alternate/og/twitter tags")
    title = re.findall(r"<title>([^<]*)</title>", text)
    description = re.findall(r'<meta name="description"\s+content="([^"]*)">', text)
    if len(title) != 1 or len(description) != 1:
        raise LocaleError("[SEO-SHELL] expected one <title> and one meta description")
    title, description = html.unescape(title[0]).strip(), " ".join(html.unescape(description[0]).split())
    image = render_pages.absolute(render_pages.profile_base(profile), OG_IMAGE["path"])
    tags = [f'    <link rel="canonical" href="{html.escape(url, quote=True)}">']
    if alternate_links:
        tags.append(alternate_links)
    for prop, value in (("og:type", og_type), ("og:site_name", "Ünal Büyüksungur"), ("og:title", title),
                        ("og:description", description), ("og:url", url), ("og:image", image),
                        ("og:image:type", OG_IMAGE["type"]), ("og:image:width", OG_IMAGE["width"]),
                        ("og:image:height", OG_IMAGE["height"]), ("og:image:alt", title)):
        tags.append(f'    <meta property="{prop}" content="{html.escape(value, quote=True)}">')
    for name, value in (("twitter:card", "summary_large_image"), ("twitter:title", title),
                        ("twitter:description", description), ("twitter:image", image)):
        tags.append(f'    <meta name="{name}" content="{html.escape(value, quote=True)}">')
    anchor = re.search(r'    <meta property="og:locale" content="[a-z]{2}_[A-Z]{2}">\r?\n', text)
    if anchor is None:
        raise LocaleError("[SEO-SHELL] og:locale line not found")
    newline = "\r\n" if anchor.group(0).endswith("\r\n") else "\n"
    block = newline.join("\n".join(tags).split("\n")) + newline
    return text[:anchor.end()] + block + text[anchor.end():]


def faq_json_ld(text):
    """Görev 226: TR stüdyo sayfasındaki SSS öğelerinden FAQPage JSON-LD (düz metin; sıra korunur).
    Görev 240: video sayfasında her dilde, yerelleştirilmiş SSS'den üretilir."""
    def plain(fragment):
        return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())

    items = FAQ_ITEM.findall(text)
    if not items:
        raise LocaleError("[STUDIO-FAQ] no FAQ items on the studio page")
    data = {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": plain(question),
                            "acceptedAnswer": {"@type": "Answer", "text": plain(answer)}}
                           for question, answer in items]}
    script = ('<script type="application/ld+json">'
              + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>")
    newline = "\r\n" if "\r\n" in text else "\n"
    return replace_once(text, "</head>", script + newline + "</head>")


def music_showcase(text, catalog, locale, messages):
    """Görev 224: ana sayfa Müzik vitrini — katalogdan sayılar ve öne çıkan eser kartları (statik HTML)."""
    stats = {"works": len(catalog["works"]), "recordings": len(catalog["recordings"]),
             "collections": len(catalog["collections"])}
    for key, value in stats.items():
        text, count = re.subn(r'(<dd data-home-stat="' + key + r'">)[^<]*(</dd>)',
                              lambda m: m[1] + str(value) + m[2], text)
        if count != 1:
            raise LocaleError(f"[HOME-STATS] {key}: expected one placeholder")
    works = {w["id"]: w for w in catalog["works"]}
    covers = {c["id"]: c for c in catalog["covers"]}
    cards = []
    for work_id in FEATURED_WORKS:
        work = works.get(work_id)
        recordings = [r for r in catalog["recordings"] if r["workId"] == work_id]
        if work is None or not recordings or not WORK_ID.fullmatch(work_id):
            raise LocaleError(f"[HOME-FEATURED] unknown work or no recording: {work_id}")
        cover = covers.get(render_pages.primary_recording(recordings).get("coverId"))
        images = {i["width"]: cover_url("", i) for i in (cover or {}).get("webImages", [])}
        if 400 not in images or 800 not in images:
            raise LocaleError(f"[HOME-FEATURED] {work_id}: 400/800 cover images missing")
        title = html.escape(work["title"], quote=False)
        alt = html.escape(work["title"] + " " + lookup(messages, locale, "music.cover"), quote=True)
        cards.append(
            f'                    <li><a class="featured-work" href="music/work/{work_id}.html">'
            f'<img src="{images[400]}" srcset="{images[400]} 400w, {images[800]} 800w" '
            f'sizes="(max-width: 1100px) 45vw, 22vw" width="400" height="400" loading="lazy" decoding="async" '
            f'alt="{alt}"><span>{title}</span></a></li>')
    marker = "                    <!-- FEATURED_WORKS -->"
    if text.count(marker) != 1:
        raise LocaleError("[HOME-FEATURED] expected one FEATURED_WORKS marker")
    return text.replace(marker, "\n".join(cards))


def new_song_bar(text, catalog, locale, messages):
    """Görev 253: ana sayfa duyuru şeridi — en son addedAt'e sahip eser(ler). Gizli üretilir; 30 günlük süre ve
    kapatma tercihi tarayıcıda denetlenir (new-song.js)."""
    def t(key):
        return html.escape(lookup(messages, locale, key), quote=True)

    dates = [w.get("addedAt") for w in catalog["works"]]
    if not all(isinstance(d, str) and REVIEW_DATE.fullmatch(d) for d in dates):
        raise LocaleError("[HOME-NEW] her eserde addedAt (YYYY-MM-DD) olmalı")
    latest = max(dates)
    works = sorted((w for w in catalog["works"] if w["addedAt"] == latest), key=lambda w: w["id"])
    if not all(WORK_ID.fullmatch(w["id"]) for w in works):
        raise LocaleError("[HOME-NEW] geçersiz eser kimliği")
    single = len(works) == 1
    href = f"music/work/{works[0]['id']}.html" if single else "music/#katalog"
    titles = html.escape(", ".join(w["title"] for w in works), quote=False)
    lang = f' lang="{works[0]["language"]}"' if single else ""
    newline = "\r\n" if "\r\n" in text else "\n"
    bar = newline.join([
        f'    <aside class="new-song" id="new-song" data-added="{latest}" '
        f'data-works="{",".join(w["id"] for w in works)}" hidden>',
        f'        <p class="new-song-text" role="status"><a href="{href}">'
        f'<span class="new-song-label">{t("home.newSong" if single else "home.newSongs")}</span> '
        f'<span class="new-song-title"{lang}>{titles}</span> '
        f'<span class="new-song-cta">{t("home.newSongListen")}</span></a></p>',
        f'        <button class="new-song-close" type="button" aria-label="{t("home.newSongClose")}">'
        '<span aria-hidden="true">×</span></button>',
        "    </aside>"])
    return replace_once(text, "    <!-- NEW_SONG -->", bar)


def studio_samples(text, catalog, locale, messages, samples=STUDIO_SAMPLES, prefix="../", need_video=False):
    """Görev 239: stüdyo "Örnek dinle" kartları (statik HTML): kapak, başlık, katalogdaki dinleme bağlantıları,
    YouTube videosu varsa tıkla-yükle oynatıcı ve eser sayfası bağlantısı.
    Görev 240: video sayfası aynı bileşeni kendi eser listesi ve göreli kökü (prefix) ile kullanır; videosuz eser
    build'i durdurur (need_video)."""
    def t(key):
        return lookup(messages, locale, key)

    def esc(value):
        return html.escape(value, quote=True)

    collections = {c["slug"]: {m["workId"] for m in c["members"]} for c in catalog["collections"]}
    covers = {c["id"]: c for c in catalog["covers"]}
    cards = []
    for title, slug in samples:
        found = [w for w in catalog["works"] if w["title"] == title and w["id"] in collections.get(slug, ())]
        if len(found) != 1:
            raise LocaleError(f"[STUDIO-SAMPLES] {title!r} ({slug}) katalogda bulunamadı")
        work = found[0]
        recording = render_pages.primary_recording([r for r in catalog["recordings"] if r["workId"] == work["id"]])
        images = {i["width"]: cover_url(prefix, i) for i in covers[recording["coverId"]]["webImages"]}
        href = f"{prefix}music/work/{work['id']}.html"
        image = (f'<img src="{images[400]}" srcset="{images[400]} 400w, '
                 f'{images[800]} 800w" '
                 f'sizes="(max-width: 640px) 90vw, 300px" width="400" height="400" loading="lazy" decoding="async" '
                 f'alt="{esc(work["title"] + " " + t("music.cover"))}">')
        video = next((v for v in recording.get("videos") or [] if v.get("provider") == "youtube"
                      and YOUTUBE_ID.fullmatch(v.get("videoId") or "")), None)
        if need_video and video is None:
            raise LocaleError(f"[STUDIO-SAMPLES] {title!r}: YouTube videosu yok")
        links = []
        for key, label in SAMPLE_LINKS:
            url = (recording.get("links") or {}).get(key)
            if isinstance(url, str) and url.startswith("https://"):
                links.append((url, t(label)))
        if video:
            name = work["title"] + " — " + t("music.video")
            media = (f'<button class="sample-play" type="button" data-video-id="{video["videoId"]}" '
                     f'data-video-title="{esc(name + " (YouTube)")}" '
                     f'aria-label="{esc(t("music.play") + ": " + name + " (YouTube" + t("music.playerLoads") + ")")}">'
                     f'{image}<span class="sample-play-icon" aria-hidden="true"></span></button>')
            links.append(("https://www.youtube.com/watch?v=" + video["videoId"], t("music.youtubeWatch")))
        else:
            media = f'<a href="{href}" tabindex="-1" aria-hidden="true">{image}</a>'
        listen = "".join(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">'
                         f'{html.escape(label, quote=False)}'
                         f'<span class="visually-hidden">{html.escape(t("music.newTab"), quote=False)}</span></a></li>'
                         for url, label in links)
        cards.append(f'                <li class="sample-card"><div class="sample-media">{media}</div>'
                     f'<h3 class="sample-title"><a href="{href}">{html.escape(work["title"], quote=False)}</a></h3>'
                     f'<ul class="sample-links">{listen}'
                     f'<li><a href="{href}">{html.escape(t("studio.samplesWork"), quote=False)}</a></li></ul></li>')
    newline = "\r\n" if "\r\n" in text else "\n"
    return replace_once(text, "                <!-- STUDIO_SAMPLES -->", newline.join(cards))


def load_reviews(data):
    """Görev 239: reviews.json'u doğrular. Alanlar: name, text, package, date (YYYY-MM-DD), promo (bool), lang."""
    try:
        reviews = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LocaleError(f"[STUDIO-REVIEWS] reviews.json okunamadı: {exc}") from None
    if not isinstance(reviews, list):
        raise LocaleError("[STUDIO-REVIEWS] reviews.json bir dizi olmalı")
    fields = {"name", "text", "package", "date", "promo", "lang"}
    for i, review in enumerate(reviews):
        if not isinstance(review, dict) or set(review) != fields:
            raise LocaleError(f"[STUDIO-REVIEWS] #{i}: alanlar tam olarak {sorted(fields)} olmalı")
        if not isinstance(review["name"], str) or not REVIEW_NAME.fullmatch(review["name"]):
            raise LocaleError(f"[STUDIO-REVIEWS] #{i}: name 'Ad S.' biçiminde olmalı (ad + soyadın baş harfi)")
        for key in ("text", "package"):
            if not isinstance(review[key], str) or not review[key].strip():
                raise LocaleError(f"[STUDIO-REVIEWS] #{i}: {key} boş olamaz")
        if not isinstance(review["date"], str) or not REVIEW_DATE.fullmatch(review["date"]):
            raise LocaleError(f"[STUDIO-REVIEWS] #{i}: date YYYY-MM-DD olmalı")
        if not isinstance(review["promo"], bool) or review["lang"] not in ("tr", "en", "de"):
            raise LocaleError(f"[STUDIO-REVIEWS] #{i}: promo true/false, lang tr/en/de olmalı")
    return reviews


def studio_reviews(text, reviews, locale, messages):
    """Görev 239: "Yorumlar" bölümü SSS'den hemen önce; yorum yoksa bölüm (ve işaretçi) hiç yer almaz."""
    marker = "        <!-- STUDIO_REVIEWS -->"
    newline = "\r\n" if "\r\n" in text else "\n"
    if not reviews:
        return replace_once(text, marker + newline, "")
    items = []
    for review in reviews:
        year, month, day = REVIEW_DATE.fullmatch(review["date"]).groups()
        badge = (' <span class="review-badge">' + html.escape(lookup(messages, locale, "studio.reviewPromo"), quote=False)
                 + "</span>") if review["promo"] else ""
        items.append(f'                <li class="review"><blockquote lang="{review["lang"]}"><p>'
                     f'{html.escape(review["text"].strip(), quote=False)}</p></blockquote>'
                     f'<p class="review-meta"><span class="review-name">{html.escape(review["name"], quote=False)}</span>'
                     f' · {html.escape(review["package"], quote=False)} · '
                     f'<time datetime="{review["date"]}">{day}.{month}.{year}</time>{badge}</p></li>')
    section = newline.join([
        '        <section class="studio-section studio-reviews" aria-labelledby="studio-reviews">',
        '            <h2 id="studio-reviews">' + html.escape(lookup(messages, locale, "studio.reviews"), quote=False)
        + "</h2>",
        '            <ul class="review-list">', *items, "            </ul>", "        </section>"])
    return replace_once(text, marker, section)


def load_podcasts(data):
    """Görev 255: podcasts.json'u doğrular (zorunlu alanlar, benzersiz kimlikler, tarih, özet, 400/800 görsel)."""
    try:
        episodes = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LocaleError(f"[PODCAST] podcasts.json okunamadı: {exc}") from None
    if not isinstance(episodes, list) or not episodes:
        raise LocaleError("[PODCAST] podcasts.json boş olmayan bir dizi olmalı")
    fields = {"id", "youtubeId", "youtubeTitle", "series", "episodeTitle", "title", "publishedAt", "duration",
              "summary", "webImages"}
    series = {key: name for key, name, _lang in PODCAST_SERIES}
    ids, videos = set(), set()
    for i, episode in enumerate(episodes):
        if not isinstance(episode, dict) or set(episode) != fields:
            raise LocaleError(f"[PODCAST] #{i}: alanlar tam olarak {sorted(fields)} olmalı")
        pid, video = episode["id"], episode["youtubeId"]
        if not isinstance(pid, str) or not PODCAST_ID.fullmatch(pid) or pid in ids:
            raise LocaleError(f"[PODCAST] #{i}: geçersiz ya da yinelenen id {pid!r}")
        if not isinstance(video, str) or not YOUTUBE_ID.fullmatch(video) or video in videos:
            raise LocaleError(f"[PODCAST] {pid}: geçersiz ya da yinelenen youtubeId {video!r}")
        ids.add(pid)
        videos.add(video)
        for key in ("youtubeTitle", "episodeTitle", "title", "summary"):
            value = episode[key]
            if not isinstance(value, str) or not value.strip() or (key != "youtubeTitle" and value != value.strip()):
                raise LocaleError(f"[PODCAST] {pid}: {key} boş ya da baş/son boşluklu")
        if episode["series"] not in series:
            raise LocaleError(f"[PODCAST] {pid}: bilinmeyen seri {episode['series']!r}")
        if episode["title"] != f"{series[episode['series']]} / {episode['episodeTitle']}":
            raise LocaleError(f"[PODCAST] {pid}: title 'Seri / Bölüm' biçiminde olmalı")
        if len(episode["summary"]) > PODCAST_SUMMARY_MAX:
            raise LocaleError(f"[PODCAST] {pid}: summary {PODCAST_SUMMARY_MAX} karakteri aşıyor")
        date = episode["publishedAt"]
        try:
            if not isinstance(date, str) or not REVIEW_DATE.fullmatch(date):
                raise ValueError
            datetime.date.fromisoformat(date)
        except ValueError:
            raise LocaleError(f"[PODCAST] {pid}: publishedAt YYYY-MM-DD olmalı") from None
        if type(episode["duration"]) is not int or episode["duration"] <= 0:
            raise LocaleError(f"[PODCAST] {pid}: duration pozitif tam sayı (saniye) olmalı")
        images = episode["webImages"]
        if not isinstance(images, list) or [x.get("width") for x in images] != [400, 800] \
                or [x.get("path") for x in images] != [f"thumbs/{pid}-400.webp", f"thumbs/{pid}-800.webp"]:
            raise LocaleError(f"[PODCAST] {pid}: 400 ve 800 genişlikli küçük resim gerekli")
    return episodes


def podcast_cards(text, episodes, locale, messages):
    """Görev 255–256: seri sırasıyla statik kartlar. Seri adı, bölüm adı ve özet çevrilmez; tarih gösterilmez."""
    def t(key):
        return lookup(messages, locale, key)

    prefix = "" if locale == "tr" else "../../podcast/"
    order = {key: n for n, (key, _name, _lang) in enumerate(PODCAST_SERIES)}
    names = {key: (name, lang) for key, name, lang in PODCAST_SERIES}
    cards = []
    for position, episode in enumerate(sorted(episodes, key=lambda e: (order[e["series"]], e["id"]))):
        name, lang = names[episode["series"]]
        seconds = episode["duration"]
        duration = (f'{seconds} {t("podcast.seconds")}' if seconds < 60
                    else f'{(seconds + 30) // 60} {t("podcast.minutes")}')
        urls = []
        for image in episode["webImages"]:
            digest = image.get("sha256")
            if not isinstance(digest, str) or not SHA256_HEX.fullmatch(digest):
                raise LocaleError(f"[COVER-VERSION] {image.get('path')!r}: geçerli sha256 yok")
            urls.append(f"{prefix}{image['path']}?v={digest[:COVER_VERSION_LENGTH]}")
        lazy = ' loading="lazy"' if position >= 4 else ""
        cards.append(
            f'                <li data-id="{episode["id"]}" data-series="{episode["series"]}">'
            f'<article class="work-card"><div class="work-cover podcast-cover">'
            f'<img src="{urls[0]}" srcset="{urls[0]} 400w, {urls[1]} 800w" '
            f'sizes="(min-width: 1200px) 22vw, (min-width: 900px) 29vw, 45vw" width="400" height="225"{lazy} '
            f'decoding="async" alt=""></div><div class="work-body">'
            f'<p class="podcast-series" lang="{lang}">{html.escape(name, quote=False)}</p><h3 lang="{lang}">'
            f'<a class="work-open" href="https://www.youtube.com/watch?v={episode["youtubeId"]}" '
            f'target="_blank" rel="noopener noreferrer" data-video-id="{episode["youtubeId"]}">'
            f'{html.escape(episode["episodeTitle"], quote=False)}</a></h3>'
            f'<p class="work-meta"><span>{html.escape(duration, quote=False)}</span></p>'
            f'<p class="podcast-summary" lang="tr">{html.escape(episode["summary"], quote=False)}</p>'
            f'</div></article></li>')
    newline = "\r\n" if "\r\n" in text else "\n"
    chips = [("", t("music.everything"), None, len(episodes))]
    chips += [(key, name, lang, sum(e["series"] == key for e in episodes)) for key, name, lang in PODCAST_SERIES]
    buttons = [f'                        <button class="chip" type="button" data-series="{key}" '
               f'aria-pressed="{"false" if key else "true"}">'
               + (f'<span lang="{lang}">{html.escape(name, quote=False)}</span>' if lang else html.escape(name, quote=False))
               + f'<span class="chip-count"> · {count}</span></button>' for key, name, lang, count in chips]
    text = replace_once(text, "                        <!-- PODCAST_SERIES -->", newline.join(buttons))
    return replace_once(text, "                <!-- PODCAST_CARDS -->", newline.join(cards))


# Görev 262: sosyal medya hesapları — kartlar build sırasında işlenir; dosya ayrıca yayımlanmaz.
ACCOUNTS = "v2/social/data/accounts.json"
# anahtar: (görünen ad, küçük vurgu rengi, düğme metni anahtarı, 24×24 sade simge)
SOCIAL_PLATFORMS = {
    "instagram": ("Instagram", "#d6336c", "social.follow",
                  '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17 7h.01"/>'),
    "youtube": ("YouTube", "#e62117", "social.subscribe",
                '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10 9l5 3-5 3z"/>'),
    "tiktok": ("TikTok", "#25c4cc", "social.follow", '<path d="M14 3v12a4 4 0 1 1-4-4M14 3c.5 3 2.5 4.700 5 5"/>'),
    "facebook": ("Facebook", "#1877f2", "social.openPage",
                 '<circle cx="12" cy="12" r="9"/><path d="M15 8h-1.500A1.500 1.500 0 0 0 12 9.500V21M9.500 13h5"/>'),
    "linkedin": ("LinkedIn", "#0a66c2", "social.connect",
                 '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 10v7M8 7h.01M12 17v-7M12 13a2.500 2.500 0 0 1 5 0v4"/>'),
    "threads": ("Threads", "#8b8f99", "social.follow",
                '<path d="M19 8c-1.500-6-13-7-13.500 4S16 23 18 16c1-4.500-8-6-8.500-1.500S16 18 15.500 11C15 7 10.500 7 9 9"/>'),
    "x": ("X", "#8b8f99", "social.follow", '<path d="M4 4l16 16M20 4L4 20"/>'),
    "nsosyal": ("NSosyal", "#2f6bff", "social.follow",
                '<path d="M3 21V12a9 9 0 1 1 9 9z"/><path d="M9 16V9l6 7V9"/>'),
}


SHOT_BG = re.compile(r"#[0-9a-f]{6}")


def social_icon(platform):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true" focusable="false">' + SOCIAL_PLATFORMS[platform][3] + "</svg>")


def load_accounts(data):
    """accounts.json'u doğrular; hesapları order sırasıyla döndürür."""
    try:
        accounts = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LocaleError(f"[SOCIAL] accounts.json okunamadı: {exc}") from None
    if not isinstance(accounts, list) or not accounts:
        raise LocaleError("[SOCIAL] accounts.json boş olmayan bir dizi olmalı")
    fields = {"id", "platform", "name", "handle", "url", "description", "shot", "shotBg", "shotEdge", "hidden", "order"}
    locales = {"tr", "en", "de"}

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    ids = set()
    for i, account in enumerate(accounts):
        if not isinstance(account, dict) or set(account) != fields:
            raise LocaleError(f"[SOCIAL] #{i}: alanlar tam olarak {sorted(fields)} olmalı")
        key = account["id"]
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9-]+", key) or key in ids:
            raise LocaleError(f"[SOCIAL] #{i}: geçersiz ya da yinelenen id {key!r}")
        ids.add(key)
        name, description = account["name"], account["description"]
        if account["platform"] not in SOCIAL_PLATFORMS or type(account["hidden"]) is not bool \
                or type(account["order"]) is not int:
            raise LocaleError(f"[SOCIAL] {key}: platform/hidden/order geçersiz")
        if not (text(name) or isinstance(name, dict) and set(name) == locales and all(map(text, name.values()))) \
                or not (isinstance(description, dict) and set(description) == locales
                        and all(map(text, description.values()))) \
                or not (account["handle"] is None or text(account["handle"])):
            raise LocaleError(f"[SOCIAL] {key}: name/handle/description geçersiz")
        url = account["url"]
        if not (url is None and account["hidden"] or isinstance(url, str) and url.startswith("https://")):
            raise LocaleError(f"[SOCIAL] {key}: görünür hesabın url'si https olmalı")
        shot = account["shot"]
        if shot is not None and ([x.get("width") for x in shot] != [400, 800]
                                 or [x.get("path") for x in shot] != [f"shots/{key}-400.webp", f"shots/{key}-800.webp"]
                                 or not all(type(x.get("height")) is int and SHA256_HEX.fullmatch(x.get("sha256") or "")
                                            for x in shot)):
            raise LocaleError(f"[SOCIAL] {key}: shot null ya da 400 ve 800 genişlikli WebP olmalı")
    for account in accounts:
        color = account["shotBg"]
        if (color is None) != (account["shot"] is None) or color is not None and not SHOT_BG.fullmatch(str(color)):
            raise LocaleError(f"[SOCIAL] {account['id']}: shotBg görüntüsü olan hesapta #rrggbb olmalı")
    for account in accounts:
        edge = account["shotEdge"]
        if edge is not None and (account["shot"] is None or not isinstance(edge, list) or len(edge) != 9
                                 or not all(SHOT_BG.fullmatch(str(c)) for c in edge)):
            raise LocaleError(f"[SOCIAL] {account['id']}: shotEdge null ya da 9 renk olmalı")
    if len({a["order"] for a in accounts}) != len(accounts):
        raise LocaleError("[SOCIAL] order değerleri benzersiz olmalı")
    return sorted(accounts, key=lambda a: a["order"])


def social_cards(text, accounts, locale, messages):
    """Görev 262: platform çipleri ve telefon biçimli hesap kartları; gizli hesaplar üretilmez."""
    def t(key):
        return lookup(messages, locale, key)

    def esc(value):
        return html.escape(value, quote=True)

    prefix = "" if locale == "tr" else "../../social/"
    visible = [a for a in accounts if not a["hidden"]]
    cards = []
    for position, account in enumerate(visible):
        label, color, action, _icon = SOCIAL_PLATFORMS[account["platform"]]
        name = account["name"] if isinstance(account["name"], str) else account["name"][locale]
        # Görev 263: kullanıcı adı olmayan hesapta satır boş ama yerinde kalır (hizalama).
        handle = f'<span class="phone-handle">{esc(account["handle"] or "")}</span>'
        if account["shot"]:
            edge = account["shotEdge"]
            fill = f'linear-gradient(to right, {", ".join(edge)})' if edge else account["shotBg"]
            urls = [f'{prefix}{x["path"]}?v={x["sha256"][:COVER_VERSION_LENGTH]}' for x in account["shot"]]
            lazy = ' loading="lazy"' if position >= 5 else ""
            screen = (f'<span class="phone-shot" style="--shot-bg: {fill}"><img src="{urls[0]}" srcset="{urls[0]} 400w, {urls[1]} 800w" '
                      f'sizes="(max-width: 480px) 284px, (max-width: 699px) 45vw, (max-width: 1099px) 30vw, 260px" '
                      f'width="400" height="{account["shot"][0]["height"]}"{lazy} decoding="async" alt=""></span>')
        else:
            screen = f'<span class="phone-shot phone-fallback">{social_icon(account["platform"])}</span>'
        cards.append(
            f'                <li data-platform="{account["platform"]}"><a class="phone" style="--brand: {color}" '
            f'href="{esc(account["url"])}" target="_blank" rel="noopener noreferrer" '
            f'aria-label="{esc(name + " — " + label + t("music.newTab"))}">'
            f'<span class="phone-screen">{screen}<span class="phone-info">'
            f'<span class="phone-platform">{social_icon(account["platform"])}{label}</span>'
            f'<strong class="phone-name">{esc(name)}</strong>{handle}'
            f'<span class="phone-desc" title="{esc(account["description"][locale])}">{esc(account["description"][locale])}</span>'
            f'<span class="phone-cta">{esc(t(action))}</span></span></span></a></li>')
    chips = [("", html.escape(t("music.everything"), quote=False), len(visible))]
    chips += [(key, SOCIAL_PLATFORMS[key][0], sum(a["platform"] == key for a in visible))
              for key in dict.fromkeys(a["platform"] for a in visible)]
    buttons = [f'                        <button class="chip" type="button" data-platform="{key}" '
               f'aria-pressed="{"false" if key else "true"}">{label}<span class="chip-count"> · {count}</span></button>'
               for key, label, count in chips]
    newline = "\r\n" if "\r\n" in text else "\n"
    text = replace_once(text, "                        <!-- SOCIAL_PLATFORMS -->", newline.join(buttons))
    return replace_once(text, "                <!-- SOCIAL_CARDS -->", newline.join(cards))


def studio_orders_closed(text, expected=4):
    """Görev 232: kaynak (TR) stüdyo sayfasında satın alma bağlantılarını pasifleştirir ve not ekler.
    Görev 240: video sayfasında üç bağlantı (expected=3)."""
    text, count = BUY_LINK.subn(lambda m: f'<span class="{m["cls"]} is-soon" role="link" aria-disabled="true" '
                                          f'{m["desc"]}>{BUY_SOON[m["cls"]]}</span>', text)
    if count != expected or "shopier.com" in text:
        raise LocaleError(f"[STUDIO-ORDERS] expected {expected} Shopier purchase links, found {count}")
    newline = "\r\n" if "\r\n" in text else "\n"
    note = ('            <p class="studio-soon-note" role="note">Siparişler çok yakında açılıyor. Sorularınız için '
            '<a href="mailto:destek@unalbuyuksungur.com">destek@unalbuyuksungur.com</a></p>' + newline)
    grid = re.search(r'            <div class="studio-grid[^"]*">', text)
    if grid is None:
        raise LocaleError("[STUDIO-ORDERS] package grid not found")
    return replace_once(text, grid[0], note + grid[0])


def hide_legal_links(text, inline_links=3):
    """Görev 232: siparişler kapalıyken stüdyo sayfasındaki yasal metin bağlantıları gösterilmez (metin kalır).
    Görev 240: video sayfasında yalnız footer bağlantısı vardır (inline_links=0)."""
    text, footer = LEGAL_FOOTER_LINK.subn("", text)
    text, inline = LEGAL_LINK.subn(r"\1", text)
    if footer != 1 or inline != inline_links or "yasal/" in text:
        raise LocaleError("[STUDIO-ORDERS] unexpected legal links on the studio page")
    return text


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise LocaleError(f"[I18N-TEMPLATE] expected one {old[:75]!r}, found {text.count(old)}")
    return text.replace(old, new, 1)


def relative_route(source, locale, route):
    dest = ROOT + (locale + "/" if locale != "tr" else "") + route
    rel = posixpath.relpath(dest, posixpath.dirname(source))
    if (not route or route.endswith("/")) and not rel.endswith("/"):
        rel += "/"
    return rel


def render_page(text, locale, surface, messages, config, work=None, profile="preview", catalog=None,
                orders_open=None, reviews=None, video_orders_open=None, podcasts=None, accounts=None):
    """Localize a source HTML document while keeping stable catalog facts and shared assets."""
    original, route = SURFACES[surface]
    orders_open = STUDIO_ORDERS_OPEN if orders_open is None else orders_open
    video_orders_open = VIDEO_ORDERS_OPEN if video_orders_open is None else video_orders_open
    if surface == "studio" and not orders_open:
        text = studio_orders_closed(text)
    if surface == "video" and not video_orders_open:
        text = studio_orders_closed(text, expected=3)
    if surface == "studio":
        if catalog is None:
            raise LocaleError("[STUDIO-SAMPLES] the studio page needs the catalog")
        text = studio_samples(text, catalog, locale, messages)
    if surface == "video":
        if catalog is None:
            raise LocaleError("[STUDIO-SAMPLES] the video page needs the catalog")
        text = studio_samples(text, catalog, locale, messages, VIDEO_SAMPLES, "../../", need_video=True)
    if surface == "home":
        if catalog is None:
            raise LocaleError("[HOME-FEATURED] the home page needs the catalog")
        text = music_showcase(text, catalog, locale, messages)
        text = new_song_bar(text, catalog, locale, messages)
    if surface == "studio" and locale == "tr":
        text = faq_json_ld(text)
    seo_route = {"home": "", "catalog": "music/", "work": "music/work/", "studio": "studio/",
                 "privacy": "privacy/", "video": "studio/video/",
                 "podcast": "podcast/", "social": "social/"}[surface]
    if work is not None:
        if not WORK_ID.fullmatch(work["id"]):
            raise LocaleError("[I18N-WORK] invalid work id")
        route = "music/work/" + work["id"] + ".html"
        seo_route = "music/work/" + work["id"]
    dest = ROOT + (locale + "/" if locale != "tr" else "") + route

    if locale != "tr":
        text = replace_once(text, '<html lang="tr"', f'<html lang="{locale}"')
        text = localize_text(text, locale, messages)
        if surface in SHELL_ROUTES:
            description_key = {"home": "home.meta", "catalog": "music.description",
                               "studio": "studio.meta", "privacy": "privacy.meta", "video": "video.meta",
                               "podcast": "podcast.meta", "social": "social.meta"}[surface]
            # Görev 221: the attribute may be wrapped onto the next line (\s+), which previously left it untranslated.
            text = re.sub(r'(<meta name="description"\s+content=")[^"]*(")',
                          lambda m: m[1] + html.escape(lookup(messages, locale, description_key), quote=True) + m[2],
                          text, count=1)
        if surface == "home":
            # Görev 223: "Yazılar Türkçedir." notu yalnız EN/DE ana sayfada; TR kaynakta yoktur.
            text, notes = re.subn(r'(<h2 class="section-title" id="yazilar-baslik">[^<]*</h2>\n)',
                                  lambda m: m[1] + '                <p class="section-lead lang-note">'
                                  + html.escape(lookup(messages, locale, "home.writing.note"), quote=False) + "</p>\n",
                                  text, count=1)
            if notes != 1:
                raise LocaleError("[I18N-TEMPLATE] writing heading not found")
            text = replace_once(text, "<span data-external-display>ÜNALBLOG</span>'a Git",
                                (("Visit " if locale == "en" else "Zum ") +
                                 "<span data-external-display>ÜNALBLOG</span>"))
        if surface == "work" and work is not None:
            title = html.escape(work["title"], quote=True)
            name = "My Music" if locale == "en" else "Meine Musik"
            text = replace_once(text, f"{title} | Müzik Dünyam | Ünal Büyüksungur",
                                f"{title} | {name} | Ünal Büyüksungur")
            language = {"tr": ("Turkish", "türkisches"), "de": ("German", "deutsches"),
                        "en": ("English", "englisches")}[work["language"]]
            # Görev 236/247: yalnız gerçekten yayımlanmış söz/hikâye ve videodan söz edilir; hiçbiri yoksa "Yakında".
            own = [r for r in (catalog or {}).get("recordings", []) if r["workId"] == work["id"]]
            has_video = bool(own) and render_pages.has_video(render_pages.primary_recording(own))
            present = [render_pages.published(work, "lyrics"), render_pages.published(work, "story"), has_video]

            def join_list(items, word):
                return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]
            if locale == "en":
                article = "an" if language[0][0] in "AEIOU" else "a"
                items = [n for n, ok in zip(("original lyrics", "story", "music video"), present) if ok]
                description = (f"{work['title']} is {article} {language[0]} work by Ünal Büyüksungur. "
                               + (f"Explore its {join_list(items, 'and')}." if items else "Coming soon."))
            else:
                items = [n for n, ok in zip(("Originaltext", "Geschichte", "Musikvideo"), present) if ok]
                description = (f"{work['title']} ist ein {language[1]} Werk von Ünal Büyüksungur. "
                               + (f"{join_list(items, 'und')} entdecken." if items else "Bald verfügbar."))
            for attr in ('name="description"', 'property="og:description"', 'name="twitter:description"'):
                pattern = r'(<meta ' + attr + r' content=")[^"]*(")'
                text, n = re.subn(pattern, lambda m: m[1] + html.escape(description, quote=True) + m[2], text)
                if n != 1:
                    raise LocaleError("[I18N-META] missing " + attr)
        text = replace_once(text, 'property="og:locale" content="tr_TR"',
                            'property="og:locale" content="' + config["ogLocales"][locale] + '"')
        old_canonical = locale_url("tr", seo_route, profile)
        new_canonical = locale_url(locale, seo_route, profile)
        if work is not None:
            text = replace_once(text, 'rel="canonical" href="' + old_canonical + '"',
                                'rel="canonical" href="' + new_canonical + '"')
            text = replace_once(text, 'property="og:url" content="' + old_canonical + '"',
                                'property="og:url" content="' + new_canonical + '"')
        elif surface == "work":
            text = replace_once(text, "Eser | Müzik Dünyam | Ünal Büyüksungur",
                                ("Work | My Music" if locale == "en" else "Werk | Meine Musik") + " | Ünal Büyüksungur")
        # Görev 221: blog/ is Turkish-only; EN/DE pages link to the Turkish one.
        # Görev 231: privacy/ is localized, so EN/DE pages link to their own privacy page (no rewrite).
        # Görev 231: shared header submenu assets (site-nav.css/js) live at the site root.
        changes = {
            "home": {"images/": "../images/", "external-links.js": "../external-links.js",
                     "i18n/": "../i18n/", "blog/": "../blog/", "site-nav.": "../site-nav.",
                     "music/images/": "../music/images/", "music/freshness.js": "../music/freshness.js",
                     "new-song.js": "../new-song.js"},
            "catalog": {"catalog.css": "../../music/catalog.css", "catalog.js": "../../music/catalog.js",
                        "freshness.js": "../../music/freshness.js",
                        "../images/": "../../images/", "../external-links.js": "../../external-links.js",
                        "../i18n/": "../../i18n/", "../site-nav.": "../../site-nav."},
            "work": {"../catalog.css": "../../../music/catalog.css", "work.css": "../../../music/work/work.css",
                      "../freshness.js": "../../../music/freshness.js",
                      "work.js": "../../../music/work/work.js", "../../external-links.js": "../../../external-links.js",
                      "../../images/": "../../../images/", "../../i18n/": "../../../i18n/",
                      "../../site-nav.": "../../../site-nav."},
            "studio": {"../music/catalog.css": "../../music/catalog.css",
                       "studio.css": "../../studio/studio.css", "../images/": "../../images/",
                       "../music/images/": "../../music/images/",
                       "../i18n/": "../../i18n/", "../site-nav.": "../../site-nav.",
                       "../external-links.js": "../../external-links.js", "../yasal/": "../../yasal/"},
            "privacy": {"../music/catalog.css": "../../music/catalog.css", "../blog/": "../../blog/",
                        "../images/": "../../images/", "../i18n/": "../../i18n/", "../site-nav.": "../../site-nav.",
                        "../external-links.js": "../../external-links.js"},
            # Görev 240: studio/video/ — paylaşılan dosyalar kökten; gezinme bağlantıları dil içinde kalır.
            "video": {"../../music/catalog.css": "../../../music/catalog.css",
                      "../studio.css": "../../../studio/studio.css", "../../images/": "../../../images/",
                      "../../music/images/": "../../../music/images/", "../../i18n/": "../../../i18n/",
                      "../../site-nav.": "../../../site-nav.", "../../external-links.js": "../../../external-links.js",
                      "../../yasal/": "../../../yasal/"},
            "podcast": {"../music/catalog.css": "../../music/catalog.css",
                        "../music/work/work.css": "../../music/work/work.css",
                        "../music/freshness.js": "../../music/freshness.js", "podcast.css": "../../podcast/podcast.css",
                        "podcast.js": "../../podcast/podcast.js", "../images/": "../../images/",
                        "../i18n/": "../../i18n/", "../site-nav.": "../../site-nav.",
                        "../external-links.js": "../../external-links.js"},
            "social": {"../music/catalog.css": "../../music/catalog.css",
                       "../podcast/podcast.css": "../../podcast/podcast.css", "social.css": "../../social/social.css",
                       "social.js": "../../social/social.js", "../images/": "../../images/", "../i18n/": "../../i18n/",
                       "../site-nav.": "../../site-nav.", "../external-links.js": "../../external-links.js"},
        }[surface]

        def asset(m):
            value = m.group("value")
            if m.group("name") == "href" and (value.startswith("#") or value.startswith("http")):
                return m.group(0)
            for start, replacement in changes.items():
                if value.startswith(start):
                    return m.group("name") + '="' + replacement + value[len(start):] + '"'
            return m.group(0)

        text = ASSET_ATTRIBUTE.sub(asset, text)

        # Görev 220: responsive image candidates (srcset/imagesrcset) follow the same shared-asset rewrite.
        def candidates(m):
            rewritten = []
            for candidate in m.group("value").split(","):
                parts = candidate.strip().split()
                if not parts:
                    raise LocaleError("[I18N-SRCSET] empty image candidate")
                inner = ASSET_ATTRIBUTE.match('src="' + parts[0] + '"')
                parts[0] = asset(inner)[len('src="'):-1]
                rewritten.append(" ".join(parts))
            return m.group("name") + '="' + ", ".join(rewritten) + '"'

        text = SRCSET_ATTRIBUTE.sub(candidates, text)
        # The shared music assets are loaded from the root music/ folder; navigation stays within the locale.
        if surface == "work":
            script = '<script>window.UNAL_MESSAGES=' + json.dumps(messages[locale], ensure_ascii=True,
                                                                  separators=(",", ":")) + ';</script>'
            text = replace_once(text, '</head>', script + '\n</head>')
        elif surface == "catalog":
            script = '<script>window.UNAL_MESSAGES=' + json.dumps(messages[locale], ensure_ascii=True,
                                                                  separators=(",", ":")) + ';</script>'
            text = replace_once(text, '</head>', script + '\n</head>')

    # Selector hrefs are actual static alternatives even when JavaScript is unavailable.
    def switch(m):
        target = m.group("locale")
        link = relative_route(dest, target, route if work is not None else seo_route)
        return m.group(1) + link + '"'

    text, count = SELECTOR.subn(switch, text)
    if count != 3:
        raise LocaleError("[I18N-SELECTOR] expected TR/EN/DE links")
    text = re.sub(r'(<a data-locale="(tr|en|de)"[^>]*?) aria-current="true"', r'\1', text)
    text = re.sub(r'(<a data-locale="' + locale + r'"[^>]*)(>)', r'\1 aria-current="true"\2', text, count=1)
    if work is not None:
        canonical = locale_url(locale, seo_route, profile)
        text = replace_once(text, f'<link rel="canonical" href="{canonical}">',
                            f'<link rel="canonical" href="{canonical}">\n' + alternates(seo_route, profile))
    if surface == "studio" and not orders_open:
        text = hide_legal_links(text)  # yerelleştirmeden sonra: SSS cümlesinin çevirisi parçalarla eşleşir
    if surface == "video" and not video_orders_open:
        text = hide_legal_links(text, inline_links=0)
    if surface == "video":
        text = faq_json_ld(text)  # Görev 240: her dilde, yerelleştirilmiş SSS'den
    if surface == "studio":
        # yerelleştirmeden sonra: yorum metinleri sözlükle çevrilmez, olduğu gibi kalır
        text = studio_reviews(text, reviews or [], locale, messages)
    if surface == "podcast":
        # yerelleştirmeden sonra: bölüm başlıkları ve özetler çevrilmez
        if podcasts is None:
            raise LocaleError("[PODCAST] the podcast page needs the episode list")
        text = podcast_cards(text, podcasts, locale, messages)
    if surface == "social":
        # yerelleştirmeden sonra: hesap adları sözlükle çevrilmez; açıklamalar veriden gelir
        if accounts is None:
            raise LocaleError("[SOCIAL] the social page needs the account list")
        text = social_cards(text, accounts, locale, messages)
    if surface in SHELL_ROUTES:
        text = shell_seo(text, locale, surface, profile, config)
    return text.encode("utf-8")


def render(catalog, sources, profile="preview", studio_orders_open=None, video_orders_open=None):
    if profile not in render_pages.PROFILES:
        raise LocaleError(f"[I18N-PROFILE] unknown profile: {profile!r}")
    config, messages = load_messages(lambda rel: sources[rel])
    reviews = load_reviews(sources[REVIEWS])
    podcasts = load_podcasts(sources[PODCASTS])
    accounts = load_accounts(sources[ACCOUNTS])
    tr_pages = render_pages.render_work_pages(catalog, sources[SURFACES["work"][0]], profile)
    works = {w["id"]: w for w in catalog["works"]}
    pages = {}
    for path, data in tr_pages.items():
        work = works[path.rsplit("/", 1)[-1][:-5]]
        pages[path] = render_page(data.decode("utf-8"), "tr", "work", messages, config, work, profile, catalog=catalog)
        for locale in ("en", "de"):
            pages[path.replace("v2/music/", "v2/" + locale + "/music/", 1)] = render_page(
                data.decode("utf-8"), locale, "work", messages, config, work, profile, catalog=catalog)
    # Görev 220: Turkish shells are rendered too, so every shell carries profile-specific SEO tags.
    for surface in SHELL_ROUTES:
        source = SURFACES[surface][0]
        pages[source] = render_page(sources[source].decode("utf-8"), "tr", surface, messages, config,
                                    profile=profile, catalog=catalog, orders_open=studio_orders_open,
                                    reviews=reviews, video_orders_open=video_orders_open,
                                    podcasts=podcasts, accounts=accounts)
    for locale in ("en", "de"):
        for surface, (source, route) in SURFACES.items():
            pages["v2/" + locale + "/" + route] = render_page(
                sources[source].decode("utf-8"), locale, surface, messages, config, profile=profile,
                catalog=catalog, orders_open=studio_orders_open, reviews=reviews,
                video_orders_open=video_orders_open, podcasts=podcasts, accounts=accounts)
    for rel in TR_PAGES:
        pages[rel] = tr_page_seo(sources[rel].decode("utf-8"), rel, profile).encode("utf-8")
    return pages
