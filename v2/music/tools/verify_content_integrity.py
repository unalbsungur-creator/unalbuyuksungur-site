#!/usr/bin/env python3
"""V2 müzik arşivinin güncel içerik bütünlüğü doğrulaması (yalnızca okur, hiçbir dosya yazmaz).

Görev 21'deki tek seferlik doğrulamanın (aktarım öncesi katalog yedeğine göre) sürdürülebilir hâli:
eski katalog durumunu beklemez, güncel onaylı durumu doğrular. Görev 25'ten beri: 68 bağımsız eser,
her eserde tek kayıt; ayrılan dört eser kaynak eserin söz/hikâye dosyasını paylaşır.

Her ortamda (yalnızca repo):
  katalog sayıları, eser–kayıt eşleşmeleri, içerik eşleşmeleri ve biçimi, onaylı içerik dosyalarının
  SHA-256 değerleri, WebP kapak dosyaları, açık konular.
--archive ile (yerel arşiv klasörü, repo dışı):
  sözler/hikâyeler kaynak Word belgesi ve onaylı metinlerle; katalog Görev 25 öncesi yedeğe göre;
  WebP'ler Görev 21 yedek manifestiyle.

Kullanım:
    python v2/music/tools/verify_content_integrity.py
    python v2/music/tools/verify_content_integrity.py --archive ../UNAL_MUSIC_ARCHIVE

Çıkış kodu: tüm kontroller PASS ise 0, aksi hâlde 1.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # v2/ altında __pycache__ oluşmasın (herkese açık klasör)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_catalog import RETIRED_CONTENT, SHARED_CONTENT  # noqa: E402  (kurallar tek yerde)

MUSIC_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = MUSIC_ROOT.parent.parent
CONTENT_PATH = re.compile(r"^content/(lyrics|stories)/[wr]-\d{4}\.txt$")
SOURCE_SHA256 = "e9151e8e283646c44a34eb9894203bb5dbad7e3ab7e6e223ac20a03d2a7fb3a0"
TASK25_BACKUP_CATALOG_SHA256 = "e7712b65921fc9cdd6b104409c885089f857e12ee5d2ebf298936fda65cc2e12"

# Görev 25 kullanıcı kararı: (kaynak eser, eserde kalan kayıt, ayrılan kayıt, yeni eser).
SPLITS = [
    ("w-0014", "r-0015", "r-0014", "w-0065"),  # Biliyorum: Pop | Rock Ballad
    ("w-0020", "r-0051", "r-0021", "w-0066"),  # Öyle Bir Şey (Akustik) | Böyle Bir Şey (Rock'n Roll)
    ("w-0056", "r-0059", "r-0058", "w-0067"),  # Turizmci | Turizmci (Pop Versiyon)
    ("w-0061", "r-0064", "r-0065", "w-0068"),  # Yenik Yüreğim: Pop | Thrash Metal
]
SLUGS = {"w-0020": "oyle-bir-sey", "w-0065": "biliyorum-rock-ballad-version", "w-0066": "boyle-bir-sey",
         "w-0067": "turizmci-pop-versiyon", "w-0068": "yenik-yuregim-thrash-metal-version"}
# Kayıt videoları: kayıt -> YouTube video kimliği (official-music-video). Kaynak yalnızca kanalın "Video Klip" oynatma
# listesi (ilk 49 video için yorumdaki # liste sırasıdır). Görev 36: r-0026 (ilk video). Görev 40: kalan 48 video,
# Görev 39 envanteri ve kullanıcı kararlarıyla (ör. #7 -> Sonsuza Kadar, #29 -> Rock Ballad, #43 -> Pop).
# Görev 86: Görev 85'te doğrulanan 16 eşleşme. Görev 88: kullanıcı onayıyla dört kayıt yeniden eşleştirildi.
VIDEO_DECISIONS = {
    "r-0001": "00knlTdmDiY",  # Görev 85 Ağlama
    "r-0002": "sZLUEY7nxYw",  # Görev 85 Akrep
    "r-0003": "HNKMM9pfTJ8",  # #14 Angaralı Hasret
    "r-0004": "tVrZGaPSRTw",  # #49 Anneler Günü
    "r-0005": "czSpqRazm5c",  # Görev 85 Aslan
    "r-0006": "JpjpqMk5caM",  # Görev 85 Aşkım
    "r-0007": "TtxuK4xdhUU",  # #36 Babalar Günü
    "r-0008": "HaweU9fdh6I",  # Görev 85 Balık
    "r-0009": "ytW6ihQYvgw",  # Görev 85 Başak
    "r-0010": "0BMN6o_hJUw",  # #48 Ben Boğa'yım
    "r-0011": "z5csFSoSli8",  # #6 Beni Sal
    "r-0012": "OYm6z7ehzKE",  # #41 Beni Yâr Seçtin
    "r-0013": "_ljZcwuJvWU",  # #4 Benimle Yaşlanacaktın
    "r-0014": "ppxYz3UwZ4s",  # Görev 88 Biliyorum (Rock Ballad Version)
    "r-0015": "t_-m6kXBRzk",  # Görev 88 Biliyorum (orijinal; eski #29)
    "r-0016": "MKnTF1jkwwY",  # #23 Bir Güzel Sevdim
    "r-0017": "-3WL0gfweKo",  # #9 Bir Kedim Var
    "r-0018": "FCXO_tmdo9c",  # Görev 85 Biten Sadece Zaman
    "r-0019": "-cVGyziJ1d8",  # Görev 85 Boğa
    "r-0020": "O00SvlTK7UM",  # #25 Boşver Geç
    "r-0021": "WpcQcrdfvsg",  # Görev 88 Böyle Bir Şey
    "r-0022": "1_uIKEFU5J8",  # #8 Bugün Benim Doğum Günüm
    "r-0023": "U4Y7UcDhEmY",  # #34 Çarpıldım Sana
    "r-0024": "PGvPgywoiWU",  # #32 Çat Çat Çat
    "r-0025": "KuogkPvK2PM",  # #42 Çekip Gittin
    "r-0026": "7c21yJVIsJc",  # #46 Çok Sevince İnsanı (Görev 36)
    "r-0027": "q1zwOKY3Ymk",  # #18 Du bist der Grund
    "r-0028": "ZUu-K_Qmli8",  # #10 Eksilmeyen
    "r-0029": "E5uvkGpOqTo",  # #3 Elimi Sıktın
    "r-0030": "kiMxnPIWF1Q",  # #26 Fishka
    "r-0031": "_huavYSid-8",  # #15 Gece Olunca
    "r-0032": "1_HWDHh0stg",  # #1 Günleri Saya Saya
    "r-0033": "fAmjDqgBOPU",  # #11 Haberleşiriz
    "r-0034": "wE9b3MR37IE",  # #17 Hafta
    "r-0035": "pklgS71VhRc",  # #44 Hasret Bitecek
    "r-0036": "m1RDa0-8338",  # #27 Haydi Dene
    "r-0037": "0tni7CybqP8",  # #39 Haziran
    "r-0038": "zTtH67AFB5U",  # #21 Ich meld' mich...
    "r-0039": "XdptcFOz_Q4",  # Görev 85 İkizler
    "r-0040": "NDLHL_8sCZk",  # #31 Kabuğumu Bıraktım
    "r-0041": "wIMBBZnc7J0",  # #47 Kahve Falı
    "r-0042": "wYh2OdgOGzw",  # Görev 85 Kahve Molası
    "r-0043": "LUjBENG76ZA",  # #16 Kendimi Arıyorum
    "r-0044": "3Mcc6SnIrs4",  # #33 Kiminle
    "r-0045": "4F8DNxAPebM",  # Görev 85 Koç
    "r-0046": "924i7V1cveE",  # Görev 85 Kova
    "r-0047": "xZ5bDIskUVA",  # #20 Mutlu Yıllar
    "r-0048": "AqUwsEjYzaA",  # #24 Nerdesin
    "r-0049": "UmwBKxmgsFs",  # #35 Neredeyim Ben
    "r-0050": "yPskvlLnjuo",  # Görev 85 Oğlak
    "r-0051": "z1znsVt0l6I",  # Görev 88 Öyle Bir Şey
    "r-0052": "G5RS_E5hmjE",  # #2 Sebebi Sensin
    "r-0053": "1kW3WenFU5o",  # #30 Seninle
    "r-0054": "1KhGHDbMMGQ",  # #7 Sonsuza Kadar (kullanıcı kararı; listedeki başlık "Galatasaray Marşı")
    "r-0055": "c2HxZlyjlmA",  # #40 Söz Verdim
    "r-0056": "aHjCAyxfZeI",  # #28 Tebessümler Yüzümde
    "r-0057": "u8ogn4DCO7Q",  # Görev 85 Terazi
    "r-0058": "F-mRzZU-2fI",  # #13 Turizmci (Pop Versiyon)
    "r-0059": "VaKBbcUp5RQ",  # #12 Turizmci (özgün kayıt)
    "r-0060": "H6MG3MK7oEc",  # #22 Türbülans
    "r-0061": "GvXRUO-vPsA",  # #19 Wegen Dir
    "r-0062": "wmNU02G02II",  # Görev 85 Yay
    "r-0063": "jMSxX_SbYdY",  # Görev 85 Yengeç
    "r-0064": "L7TthTFzoWM",  # #43 Yenik Yüreğim (Pop Version)
    "r-0065": "n8tlmkgthQU",  # #45 Yenik Yüreğim (Thrash Metal Version)
    "r-0066": "oDxRo89ih-0",  # #37 Yine Üşüyorum
    "r-0067": "s84iajTL2aQ",  # #5 Yoksun Ama...
    "r-0068": "lJTRetMuCzk",  # #38 Yoksun
}
VIDEO_DECISIONS_UPDATED_AT = "2026-10-21"
# Görev 221: V1 sitesindeki single bağlantılarından, eser adı ve Spotify sayfa başlığıyla birebir doğrulanan
# Spotify bağlantıları (sahip onaylı). Bir Kedim Var: tek şarkılık single albümü.
SPOTIFY_DECISIONS = {
    "r-0013": "https://open.spotify.com/track/6Zr3vhg8T0sJ35l5fGhwvI",  # Benimle Yaşlanacaktın
    "r-0015": "https://open.spotify.com/track/2x2u6eIdxcJXjwcXdmcUAN",  # Biliyorum
    "r-0017": "https://open.spotify.com/album/4fmPI48qPzsRXPXRdUvbNA",  # Bir Kedim Var
    "r-0024": "https://open.spotify.com/track/7cO5d7HGc4nKxtvD1pwMwx",  # Çat Çat Çat
    "r-0029": "https://open.spotify.com/track/0pzadgEdDUNpxLhtSTneKb",  # Elimi Sıktın
    "r-0053": "https://open.spotify.com/track/5DcxqmKthQEozgGvcg4UCU",  # Seninle
}
# Görev 225: sahibin verdiği yeni Biliyorum kapağı (kare, siyah bantsız); web görselleri bu dosyadan üretildi
# (Pillow, RGB, Lanczos, WebP quality=80, method=6). Görev 227: yeni dosya arşivde c-0015'in kaynağı oldu
# (eski Biliyorum.jpg arşivde covers/_replaced/ altında). Görev 21/25 yedeklerine göre kalıcı fark kaydı:
# "source" -> kaynak alanları, yol -> (bayt, SHA-256).
COVER_DECISIONS = {
    "c-0015": {
        "source": {"sourceFileName": "biliyorum-yeni-kapak.jpg", "width": 1254, "height": 1254, "bytes": 415171,
                   "sha256": "f8347ecab951d613bfa068935344cfde0edab1e0eb905875e3d5777a650e2da4"},
        "images/c-0015-400.webp": (30730, "203eb2520a9fde4776d17d03a8636507db87e28efebe2e8a5a236574336f5782"),
        "images/c-0015-800.webp": (98490, "674af8098e00d042b719d5059dec48c4c702e9da4198d6d37cfafc8b2e6e00c5"),
        "images/c-0015-1200.webp": (176938, "5dbac967756792065b01874305d4a7bcc353f24b663c709007492d206c3c2c31"),
    },
    # Görev 241: sahip arşivdeki "Anneler Günü.jpg" dosyasını yeni kare (3000×3000) görselle değiştirdi; web
    # görselleri aynı kuralla (Pillow, RGB, Lanczos, WebP quality=80, method=6) yeniden üretildi.
    "c-0004": {
        "source": {"sourceFileName": "Anneler Günü.jpg", "width": 3000, "height": 3000, "bytes": 1898382,
                   "sha256": "84dfd9a47b7e929d77d75aaeb8834b530f68a15e22802364538e6d8bf62cec85"},
        "images/c-0004-400.webp": (29836, "9ab4d447dd270f0133af9765b327b8a4cee19e12d944c103f032bc101e6dc474"),
        "images/c-0004-800.webp": (82404, "0d786236a52e6087c37e53a7d78e9724324315a48b10999b6de480c308954141"),
        "images/c-0004-1200.webp": (137594, "c31b88496381078ca126539b73151c1d08195c8160ff1c2b8bab1da731b5d0c9"),
    },
}
# Görev 236: arşive eklenen 10 yeni şarkı ("Yakında" durumunda). Kapaktan başka bilgi yok: söz/hikâye missing,
# tür/tarih/bağlantı/video yok, releaseStatus unreleased. Dil sahibin kararı (Rise and Shine EN, diğerleri TR).
# eser -> (başlık, slug, dil); kayıt ve kapak aynı numaradadır (w-0069 -> r-0069, c-0069).
COMING_SOON = {
    "w-0069": ("Alışamadım", "alisamadim", "tr"),
    "w-0070": ("Anlat", "anlat", "tr"),
    "w-0071": ("Benden Sonra", "benden-sonra", "tr"),
    "w-0072": ("Bu Oda", "bu-oda", "tr"),
    "w-0073": ("Gel Sevgilim", "gel-sevgilim", "tr"),
    "w-0074": ("Hacı", "haci", "tr"),
    "w-0075": ("Next Point TR", "next-point-tr", "tr"),
    "w-0076": ("Rise and Shine", "rise-and-shine", "en"),
    "w-0077": ("Rüyama Bile Girmedin", "ruyama-bile-girmedin", "tr"),
    "w-0078": ("Sonunda Gidiyorum", "sonunda-gidiyorum", "tr"),
    # Görev 246: 3 yeni eser (kapak + söz + hikâye; tür/tarih/bağlantı/video yok, "Yakında yayında").
    "w-0079": ("Gıybet", "giybet", "tr"),
    "w-0080": ("Next Point TR (Deutsch)", "next-point-tr-deutsch", "de"),
    "w-0081": ("Next Point TR (English)", "next-point-tr-english", "en"),
    # Görev 252: yeni eser (kapak + söz + hikâye + video).
    "w-0082": ("Telve", "telve", "tr"),
}
# Görev 246: söz ve hikâyesi yayımlanan "Yakında" eserleri (10 mevcut + 3 yeni = tümü); dosya içeriği CONTENT_SHA256'da sabitlenir.
CONTENT_ADDED = tuple(COMING_SOON)
# Görev 246: Next Point TR Deutsch/English, Türkçe Next Point TR (w-0075) ile uyarlama ilişkisindedir.
NEXT_POINT_RELATIONS = [{"id": "rel-0004", "source": "w-0075", "target": "w-0080", "type": "adaptation", "status": "verified"},
                        {"id": "rel-0005", "source": "w-0075", "target": "w-0081", "type": "adaptation", "status": "verified"}]
# Görev 248: kıta arasındaki ardışık boş satırlar teke indirilen eski eserler (Görev 21 manifest özetleri fazla boş satırlı metne aittir).
BLANK_COLLAPSED = (
    "content/lyrics/w-0002.txt",
    "content/lyrics/w-0005.txt",
    "content/lyrics/w-0008.txt",
    "content/lyrics/w-0009.txt",
    "content/lyrics/w-0010.txt",
    "content/lyrics/w-0015.txt",
    "content/lyrics/w-0016.txt",
    "content/lyrics/w-0019.txt",
    "content/lyrics/w-0021.txt",
    "content/lyrics/w-0024.txt",
    "content/lyrics/w-0027.txt",
    "content/lyrics/w-0028.txt",
    "content/lyrics/w-0036.txt",
    "content/lyrics/w-0037.txt",
    "content/lyrics/w-0038.txt",
    "content/lyrics/w-0039.txt",
    "content/lyrics/w-0041.txt",
    "content/lyrics/w-0042.txt",
    "content/lyrics/w-0045.txt",
    "content/lyrics/w-0048.txt",
    "content/lyrics/w-0049.txt",
    "content/lyrics/w-0053.txt",
    "content/lyrics/w-0054.txt",
    "content/lyrics/w-0055.txt",
    "content/lyrics/w-0056.txt",
    "content/lyrics/w-0057.txt",
    "content/lyrics/w-0058.txt",
    "content/lyrics/w-0059.txt",
    "content/lyrics/w-0060.txt",
    "content/lyrics/w-0063.txt",
)
COMING_SOON_UPDATED_AT = "2026-12-10"
# Görev 249: bu 13 eserin videoları yayımlandı (sahip onaylı kimlikler). eser -> videolar; sıra önemli: ilki ana
# videodur. releaseStatus videolu diğer 68 eserle aynı ("unknown"); "Yakında yayında" rozeti video ile kalkar.
RELEASED_VIDEOS = {
    "w-0069": ("3qO4L4JnOGA",),
    "w-0070": ("f4bQFhpkDDM",),
    "w-0071": ("aNjH7KHagUc",),
    "w-0072": ("f0GQQ_X0QMY",),
    "w-0073": ("0nUCctcTVk8",),
    "w-0074": ("Z3RikkbpQUM",),
    "w-0075": ("2CUqXnjGJ6A", "gV8eQxtqb6g"),
    "w-0076": ("vDPk7O-kOk8",),
    "w-0077": ("aU_1hNIKmOs",),
    "w-0078": ("E-Xb6dutaFc",),
    "w-0079": ("4-QF9T_Es-0",),
    "w-0080": ("GCt5jw8-AY8", "yP1fETMk4Cc"),
    "w-0081": ("5LjMSIcekCY", "Wgwx9GLASsQ"),
    "w-0082": ("Ae3IyHSuUNk",),  # Görev 252: Telve
}
# Görev 249: sahibin yeniden yazdığı hikâye (Görev 21 manifest özeti eski metne aittir; yeni özet CONTENT_SHA256'da).
STORY_REWRITTEN = ("content/stories/w-0024.txt",)


# Görev 253: eklenme tarihi — ilk 68 eser deponun ilk müzik arşivi commit'i (ad46f9c), sonrakiler sahip kararı.
def added_at(work_id):
    number = int(work_id[2:])
    for last, date in ((68, "2026-10-20"), (78, "2026-11-11"), (81, "2026-11-23"), (82, "2026-12-10")):
        if number <= last:
            return date
    return None


def video_list(ids):
    return [{"provider": "youtube", "videoId": v, "videoType": "official-music-video"} for v in ids]


GERMAN_ENGLISH_COLLECTION = {"title": "Almanca ve İngilizce Şarkılar",
                             "description": "Almanca ve İngilizce seslendirilen eserler."}
EMPTY_LINKS = {"spotify": None, "youtube": None, "youtubeMusic": None, "appleMusic": None, "other": []}
# Görev 25 kullanıcı onaylı site hikâyesi düzeltmesi (Ağlama, w-0001; Word belgesi değişmedi).
AGLAMA_CORRECTION = ("content/stories/w-0001.txt",
                     "1998/ Flört bitince gözler kapaklarını açtığı ve damlalar gelmeye başladı",
                     "1998/ Flört bitince gözler kapaklarını açtı ve damlalar gelmeye başladı")
# Görev 227: oi-0004 (Biliyorum kapağı) çözüldü: yeni kare kapak (Görev 225/227); listeden çıkarıldı.
CLOSED_OPEN_ISSUES = ["oi-0004"]
EXPECTED_OPEN_ISSUES = ["oi-0001", "oi-0002", "oi-0003", "oi-0005", "oi-0006", "oi-0007", "oi-0008",
                        "oi-0010", "oi-0011"]

# Onaylı içerik (Görev 20–21; Görev 22–25'te doğrulandı): dosya baytlarının SHA-256 değeri.
# Görev 25: w-0001 hikâyesi Ağlama düzeltmesiyle güncellendi; r-0058/r-0065 artık bağlı değil (RETIRED_CONTENT).
# Bir söz veya hikâye bilinçli olarak değiştirildiğinde bu tablo da aynı değişiklikte güncellenmelidir.
CONTENT_SHA256 = {
    "content/lyrics/r-0058.txt": "d1c2bc2df7f0369a20fc0a253e88bc13ab7029882e6b2e94a5157f03f54ca0ba",
    "content/lyrics/r-0065.txt": "cfb8a38ceebf5f30cfb637498e7ea13cbf7185e4b7cfdabe7931dd46ec87ba52",
    "content/lyrics/w-0001.txt": "3705191112911fbd985b49d6b4b9cefc635aea7eacd4965832111e27dc808096",
    "content/lyrics/w-0002.txt": "b106e161251c2f4c59b8a63bca62aa7ba4aefe04344fd8f93ba5a9e75679f381",
    "content/lyrics/w-0003.txt": "2a02fd17070f73c9699b2e46185229822488714dc2dad5a2acdf8d197bfebb75",
    "content/lyrics/w-0004.txt": "aad5ce35a779060e9d8d262c119caabfca6a35fa0f83a6013b7a392e85a4e6b9",
    "content/lyrics/w-0005.txt": "58b0a2d84830bd81ecd090736ac6bd91c3832168b3b631ef5f9a82a0ff491fb6",
    "content/lyrics/w-0006.txt": "12e3ea58ba0755604997e3632bce4aa393d498ad79a2d2043c4d2c8a8dc54636",
    "content/lyrics/w-0007.txt": "6c1f14215e3aec4b6e8dfde3160940f4e79b0a51ad3c389ff87456c0dbd227fe",
    "content/lyrics/w-0008.txt": "d56f14cb88564161ada5045dde9c8a0f78c5a998b4479cec7b0c41a1b7e7338e",
    "content/lyrics/w-0009.txt": "bc91c96924f7d056c345b6c2b892239389fec5d527cc24a4043c5b37d09d969b",
    "content/lyrics/w-0010.txt": "28b3471e43fe473bb6d1f46d8955577ecc4487003975d0dcd1c6cc998a4a3c42",
    "content/lyrics/w-0011.txt": "5bcd2aaa3cc896707570a41d320192b2438107cc87ab4eab81e9d512590a117e",
    "content/lyrics/w-0012.txt": "9b5c1265a8f9064a2b9a3ddfebf49264f1f3c75bc18deb28ae3707cce59ee38c",
    "content/lyrics/w-0013.txt": "d32becb4da467197ca3753389aa683ca822913186fa6ede6f8a4a31a8c707cd5",
    "content/lyrics/w-0014.txt": "402a70791ca35e446abb4fc30825242d3260d2853e1359bb91e4cde58be114d3",
    "content/lyrics/w-0015.txt": "7b8c968e407a277c81266ca02a5d6af5ee7d74cc04a07025eafc46e32bf4cb95",
    "content/lyrics/w-0016.txt": "ff6bba76115f920cf660765429414a291c00b13f35f92059d6272b718ca7de14",
    "content/lyrics/w-0017.txt": "2f5c9b53493e5e74318d622f0470fb77dfae03aef372c46c3126ccd523423646",
    "content/lyrics/w-0018.txt": "5413b689f08c81bbc97a02a0f9874049269b92bf9da603616cc07758fa2270b5",
    "content/lyrics/w-0019.txt": "f761faaec79abb18195679d225650542ffa8a7a09d784aa3eb39ea19f94c5fa9",
    "content/lyrics/w-0020.txt": "d614483c9a01c6f33df17f2624f0be4378b599c5b4e8ac087f5a0f3d05c53f8f",
    "content/lyrics/w-0021.txt": "311a949715b0ca58073253212231a4c22a9f5c0d3dfa562f93924e47691d7b1d",
    "content/lyrics/w-0022.txt": "ae049800e429796114a3f07aec081a0b4e62cff773b0f6aa322d3968e7c7e81a",
    "content/lyrics/w-0023.txt": "ba50c747b5bc3acd3f389cc32c80092a32410b3d3181f5eff34956a7972fba91",
    "content/lyrics/w-0024.txt": "a185d27d5bb5521e6496ff0036c0d72cbc0f2626cc92c3f48c8a7f0812b06b0f",
    "content/lyrics/w-0025.txt": "fff559b68c5c426e226305e4035e4270a11c1e08002f0e46a7a317a4d0d496ba",
    "content/lyrics/w-0026.txt": "d247080408facb1bddf5d5dfbef7fbd768b2e8d0180a6632926666afe6d225bb",
    "content/lyrics/w-0027.txt": "9ecf9d38e427facd3be1acac872ef070e3e74b2b3626ed44bc27539ffdc2aeff",
    "content/lyrics/w-0028.txt": "b666cf17e92d9ec5f99f52a4ed55f6f32b83b03df09777a510d86c0491067ab0",
    "content/lyrics/w-0029.txt": "8614fdd99ac217e0172526b50d8c4f0f21fa40ce2a4a6ec276fa3158e0e934dd",
    "content/lyrics/w-0030.txt": "baf7f7e044a959d05dea6cbcf32541a6d5bd8efbd6947a8bc4eb55f6a6ad1f9c",
    "content/lyrics/w-0031.txt": "328434fe41b43449e3023fa3aa4f79d3552c29ede525cf4cbf7f5414184167ae",
    "content/lyrics/w-0032.txt": "5ac2282f62b7e470e4c6ea17d3a09fe32e5cc40689b942b9f1212d9cb3701eff",
    "content/lyrics/w-0033.txt": "146656e3d3d99bcb49a0d8f6ee4997e60a2ad3dff6d8997daeb3c310a25459f0",
    "content/lyrics/w-0034.txt": "18ed08b401f7676a3ccc805dadd1ddc844e796348a07d52677eb7ca830de9cfb",
    "content/lyrics/w-0035.txt": "ad57073e33e432a0fe2168ce6f156f1254a7374ab0134a99dd49ba2f19445f47",
    "content/lyrics/w-0036.txt": "efd0ffb6c9f72a62026b7c3358c3f20b13b9b7871eb1c8dfa31f2ea535c83ab7",
    "content/lyrics/w-0037.txt": "d20af070cf7e9aa17ce70faeaa5cd2e5c6ceebbb2f50f19660d3114304ef0c90",
    "content/lyrics/w-0038.txt": "b9f374cef4bba1f5ed8027e963445726fadc6ab4cfdca209220507d82e404725",
    "content/lyrics/w-0039.txt": "b857ef92294f42d97ed2e3d3e900ff3799f683baafce16d3ac174ac5883f92ef",
    "content/lyrics/w-0040.txt": "f3244739a84cd32c3f0d5467a5bbf91198d86126147207c4e2128e066d7a31ab",
    "content/lyrics/w-0041.txt": "250b5bf4c1ba815351fbacea43413a971d964f88b71511e6374a649a56ac8b4b",
    "content/lyrics/w-0042.txt": "534eb7199ccde86537a2e1cba7eabfc4018c1d03cbd71e4825db9058310da179",
    "content/lyrics/w-0043.txt": "08f1d092cd245efb023afac60e8b254cc8e4f35ccfecec61dbda017ab44a6463",
    "content/lyrics/w-0044.txt": "891f6e4fcb2e46dad5d424e686a2aa9e01d6684f37accc73ef9bba0cf14e54da",
    "content/lyrics/w-0045.txt": "028b1cd9a556c60e5c5bbfa149580c7bf28c1697828d4936f7628b24a698c66d",
    "content/lyrics/w-0046.txt": "f6f8ce27b1c8f4ab34fac1861f9b2554bfbf8dc7a76c9de3250c7e9ea189a54f",
    "content/lyrics/w-0047.txt": "68be77f962ecfd7a1d0cebcfc9042e8082533d9f56c2323a5d5914c1ba7eebba",
    "content/lyrics/w-0048.txt": "7bc9d02271786cdb5df5a59b2c92f0e834937b1de52db8167f7e5dec9f5af6bb",
    "content/lyrics/w-0049.txt": "74c6c9fa9ba384139e917174b5c839f23106bb0e559d930e4e6195e5c9516720",
    "content/lyrics/w-0050.txt": "d65586b1add02392e530a913fb83dc29c3ffe78a5eccbb6fc2a47cb28305e4c0",
    "content/lyrics/w-0051.txt": "2f95dc1d3fb9941d1ce6cc509c6f6b69123d70db8fd06ba67fef412884663d81",
    "content/lyrics/w-0052.txt": "683d7e6504d8c56e719c4df9af780602f7b7f5e9366e19dfb667376461ce2353",
    "content/lyrics/w-0053.txt": "7e546aadd50bd49679282469031ca28a3c62e9e7f802a65b936a02c523836b99",
    "content/lyrics/w-0054.txt": "d6035be40e43d69606d30e87d0456c0f36ddbc70850b1bb8254a562bf784dc2a",
    "content/lyrics/w-0055.txt": "9858eb4d823ada1b6d71a7ab5830a34aee309f5e380b0305a44432776e83f0d3",
    "content/lyrics/w-0056.txt": "56f418264cb69a7126eea09559cec27b0f4240f81bd665623fd6d9eae936b144",
    "content/lyrics/w-0057.txt": "89d834c809bf5da4219ce73727df988f2f6d12ba4ecf76dedc62a9675a1e1cbd",
    "content/lyrics/w-0058.txt": "61e266588670d1491b0c4f7077baf777960befa3dfd051e2b1a69bc3ae61f04b",
    "content/lyrics/w-0059.txt": "397d97b23bb8677aaaf20e78bfbb37e9bdf312219929e5514a22dcdda87626b2",
    "content/lyrics/w-0060.txt": "544fc75dae2d845b3d3bfb189bc8a362cd09b24598c809b66504966e26a96c18",
    "content/lyrics/w-0061.txt": "ef6d179fa00ebdeb66362afecf5b1ebbe43558e81f88dee5835f71b139ee147a",
    "content/lyrics/w-0062.txt": "0de4777dc700b04d15f47dcfb8e3b99239ee543873520f3105dd783f3f1854e9",
    "content/lyrics/w-0063.txt": "80793242af4ea8822c8d7d37bb3f335d46f5441df247dc8f4d8dc73ef22e1fd7",
    "content/lyrics/w-0064.txt": "da60766883120dfb20bfafeb2a5af984a64ea49a3c1ba094dac0d9e4436da74e",
    "content/stories/w-0001.txt": "b71478171f767533f0b81689231800ca1fe35347a08e085441a26935b6daf5e6",
    "content/stories/w-0002.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0003.txt": "8738a4a7d8d376342ccfd9c862410a1863ca564aebfb900d128b17691d9980e7",
    "content/stories/w-0004.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0005.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0006.txt": "2ee19dea44fdc955e821fcf82219ad6b8f3a15ec8d9b8f79b499d7ab91866f20",
    "content/stories/w-0007.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0008.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0009.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0010.txt": "c68c2d7a113ff3359109ad8baf3db5eae2c08b8c28cf20f7d410ab5607d4800f",
    "content/stories/w-0011.txt": "2fb9d0af9cb0a2a457f82c6159f5fb1478ab6dc73e7a4b1fea16b6e84b5cc3ef",
    "content/stories/w-0012.txt": "345b579c08e76ce3017167f303d8494495ad5d6a4d5cd882f7e12b4903b144e8",
    "content/stories/w-0013.txt": "97c280113386ec919f100a6bb3bdfa923d29e00084479e69422113261ad97181",
    "content/stories/w-0014.txt": "86355ea284896e82ca882a64f53280777ad4dab8e05001f8e56926772d2fae21",
    "content/stories/w-0015.txt": "b4c525e45127ba3492c11b6e716bdb78759376662b9b2f7e8879620ce15733ad",
    "content/stories/w-0016.txt": "c3f18e290a903ef4571e72ce2d777ff444cf32d2f9c1d901197cd17f3fbc8926",
    "content/stories/w-0017.txt": "9c2e329e71f07393bda21c81174d191d5d06a234ea8eab929058e054ed0ee714",
    "content/stories/w-0018.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0019.txt": "c537f78f67ccdf1ee79bd3363118565ae328709081cc13432c7452e5228596b3",
    "content/stories/w-0020.txt": "46d6b943022f0ff227b4052dbe0d4d4c1095e4c362b6a78e93af52ffa1f4f112",
    "content/stories/w-0021.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0022.txt": "9906cd80bc74addd45c124267d8db3a9c26fb17e53dc08b48aefebc241c044a4",
    "content/stories/w-0023.txt": "0600f8c7058f73d6727619fa545b55eeeccc39d39bb098f7d5440e51de317edd",
    "content/stories/w-0024.txt": "9def236ed3b0fdfd7d067f6b86d9347b4dc710079a3f7b9eaeb5fa0dd7b03fcf",
    "content/stories/w-0025.txt": "64f1775d37b54db7720ca6a17352cfbcf23cf172df712ed317add36c163a7413",
    "content/stories/w-0026.txt": "db3c230c0023a0f63eaf323b31918631e41eb5076da40cc527cf43928da1de9b",
    "content/stories/w-0027.txt": "67ae58c5a743c86234446982416923f2d498eddbf21017eaf841a23f84e4c672",
    "content/stories/w-0028.txt": "0e53f5f4da40dec9b1d68ffdce9e33355cc2a9bc5ae7907720bfdc1df61f2c5d",
    "content/stories/w-0029.txt": "304702c39225c4a8b331b5fbf6f0e15994ded0c5d04a1685d8130480a03e962f",
    "content/stories/w-0030.txt": "598bdf8b1b289a0539fc805f7b5efd8b6073963919cef50f6d8b995d20fc9147",
    "content/stories/w-0031.txt": "18ac8de013209dc44caa4070a2eabb0a0500e1f844b0740bc48aa9a6f7d1822a",
    "content/stories/w-0032.txt": "145abe90721282f352fa27443b7edfecf286186f69a03aaee4535f78a85dd094",
    "content/stories/w-0033.txt": "14ebccad88c55d919576084f1578c127121c34b83cb7d88d594cd08174688a39",
    "content/stories/w-0034.txt": "e809c9c16be6963f1dbff6f6175d458929c83cb078d0086a268e796075ed41e9",
    "content/stories/w-0035.txt": "6390b8cf1bb5622860ffba4949569f9dcb94f7a8d4e05bb511af8a8031fe671b",
    "content/stories/w-0036.txt": "1e28cc7b693acc2d507413583a865cdba98ad17b1ea0895b22c8e71442c3fc8a",
    "content/stories/w-0037.txt": "1ee0e47dcb38824d01d6dde730e8abc4dd385de7c3ec45f1cf394e7a661456e7",
    "content/stories/w-0038.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0039.txt": "b77769547c1b8698c503b4594d12bb9a970bd1422b033bb8141ff57add572ea1",
    "content/stories/w-0040.txt": "ced425886f973e7b748ed5732485c6bc743d20470c09a5aa5f4fd8efd20891a3",
    "content/stories/w-0041.txt": "b51752e15772c74f2d871002efbc7a7b32b8e776f7a2779c45616cba1eea5d35",
    "content/stories/w-0042.txt": "d30991bc44eb7a2e45be5e60104d7c25db12ace877f9a025e500fdf9436e441a",
    "content/stories/w-0043.txt": "e67a907e0cc590dce0048598283e24e07187af7c699295adaf86f5b9ead96afc",
    "content/stories/w-0044.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0045.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0046.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0047.txt": "5880103abc913117f7e11e832d6a6296cf5a97e0d6ea7ddd411635465898e464",
    "content/stories/w-0048.txt": "4579e8cc13ec43669fb6421ed7bd63dc63ecad8f0cdeed96bc615b5f69b67741",
    "content/stories/w-0049.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0050.txt": "4ecb28043d2425c0fb32c626a15fb9de721e88e30286308ba9152a3e1b53d912",
    "content/stories/w-0051.txt": "5e1b79e0f0c1968e3f5d2d00f9ee6372f8140e97b2dfb9dbb066200781f9d379",
    "content/stories/w-0052.txt": "7e1cb4a994178061d15120e0ef2d4feed881ba24a04e483298d1a349de0d26fb",
    "content/stories/w-0053.txt": "55a2785c647fa8304c4a87ebb47be1e237111c231d98876e66e30ff546b4f08c",
    "content/stories/w-0054.txt": "76d9de2d15cb686f50f75668cdaa25a02422cb2520148ed011101b4fc693cb13",
    "content/stories/w-0055.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0056.txt": "168c6dcfea5e4d48f719bae0e235265c46630dd239a059fbc6eb37309cfbeb80",
    "content/stories/w-0057.txt": "a651e58780e95a4c75044453d250b17820617c7009c6a41abf3d57cfe32a7af2",
    "content/stories/w-0058.txt": "84ff7d7453ec741d05d776d56c363543cdd3edddd7b3f38d129c04a1c72f9327",
    "content/stories/w-0059.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0060.txt": "a42327a250fd1e130bd014d99af701c0457791b16684368acf23c144b493f025",
    "content/stories/w-0061.txt": "baeadea19880b19fe518646986fd260bf9bd9f4b5816b6cac1d368f4af319622",
    "content/stories/w-0062.txt": "cf49b5b5a67d09106cd3396d17851adabdf4c9cd1ad20c1e1dc4f325953fa32f",
    "content/stories/w-0063.txt": "b02eccecadcfdac1d515cd4c34a3405f4bd7dee5078de09c00f6c83639ecc9b7",
    "content/stories/w-0064.txt": "e914551f8e6336ede569a0df906c479f2eb4922208492d136f43185ff3ae6fac",
    # Görev 246: 13 "Yakında" eserin sözü ve hikâyesi (Word: sarki-sozleri-ve-hikayeleri-2.docx). Görev 247: sahip onaylı 4 düzeltme
    # (dışa vurdu, Lisansa, Tee-Ar → TR) + biçim temizliği (çift boşluk, noktalama öncesi boşluk, [Final Chorus – Double] notu).
    "content/lyrics/w-0069.txt": "ea15bb98bc7dea297ec2cc522edc16c9d56a7fbb1edc842cf5c6f05a5559c4a6",
    "content/stories/w-0069.txt": "3e5170ec87105adfd91dfe5869ecb99490fcf7012ec07a075c1fc9b72f781b18",
    "content/lyrics/w-0070.txt": "c733d487a021f41fc695cede27356fea9d64e623c5ff0975c387d218a4b47470",
    "content/stories/w-0070.txt": "9109fee2079d6914d3e02d8f447c25348cbfd8776494aac7bff7ed48684910ff",
    "content/lyrics/w-0071.txt": "3d5f80f1e944fd4a68d9129a7b70d95927132535c4eefaf61b455c20fd8bffe5",
    "content/stories/w-0071.txt": "c72d30aaf11d18997992bb91c3f5ae2bb30065be543d0c4cc6481b65d2c8803c",
    "content/lyrics/w-0072.txt": "5abd1a964502faec368e18c3f0f6621bebb8730622f2d6b0254f160a808ab9aa",
    "content/stories/w-0072.txt": "2e03c1e5908beb2c279cb3bcb91b765ebf32676238b961b61103ae032eeb045a",
    "content/lyrics/w-0073.txt": "cba6d047559c1cb85345598c176ce736f2ea5177384f901caaf5f71176d82f94",
    "content/stories/w-0073.txt": "28d990605134755e7341b3f0ad5bbfc45e8a7307a688cc53ccabe073fd54990c",
    "content/lyrics/w-0074.txt": "8ca51e98a2ae30a767c25d795e29f90198943da099ab66e4e3f81014507b1531",
    "content/stories/w-0074.txt": "d368a8f87cd6d17845e1b246b6c4ba9c690b8fe66bd4043f25181cfd8bb90974",
    "content/lyrics/w-0075.txt": "acaca60f8f9eadaac65f8724852dad591d16af4408f6c4272b17a7ae3735aff4",
    "content/stories/w-0075.txt": "3f75617499a05a9e56616196a4e2876b211c5cd7bf4e66953f3669fd0bf37516",
    "content/lyrics/w-0076.txt": "aab54225be46176d21873f81c70db46d932da87453bd9a175f68a147c443cb4d",
    "content/stories/w-0076.txt": "ad217eaeeab7a994819af831c7e90605b5da603a66e75bcc96f5789c1749ec7e",
    "content/lyrics/w-0077.txt": "dee7fd6e635cc44e1187862e25600566d751c751735b1ccd001ecea590b38e1f",
    "content/stories/w-0077.txt": "362489f5fbca1521d63e88837672a56021d88ceefe798713555f1fa0d4aa9083",
    "content/lyrics/w-0078.txt": "86eb99f4f2ab2e71c8d052351db010984e91bc638d6c79f7583ceb4b8a25c5d3",
    "content/stories/w-0078.txt": "7c2a64a83bf5ac755d2588a6771abd247c004763954173794af0284b33781c73",
    "content/lyrics/w-0079.txt": "0bb5779b0d35e9ea8e3242da8c38f007a35a4f81a213628ab613b9626f3a4371",
    "content/stories/w-0079.txt": "ecac51b6d8adcbaeed275d3014fd9629266cd7b0ec7544212383af4395285e2f",
    "content/lyrics/w-0080.txt": "ed948bf3a6a01aa07817f803e18332f5bb1064b7fecc0ae557a0133e4bb00c6f",
    "content/stories/w-0080.txt": "c1338d0c58c48b4d20587dadccc90666ff82222faf109d80ff07ca48c8f4a1da",
    "content/lyrics/w-0081.txt": "3ed470ca8926652a5ccd502407b22a6ce413b5d8443344a29737d8616e478c50",
    "content/stories/w-0081.txt": "3d65bb309204adb93390a1ee151e2a66969b8a0a4689c970d83fb07c3b30f885",
    "content/lyrics/w-0082.txt": "83db5dedb22bbef262e3e9dbd045f6770e9a8bbbf3dbe7e70f2cfbf499c63b89",
    "content/stories/w-0082.txt": "c2bfe6ffcd2986f1d2893353c10275ed7d8b38e3264f8a75b32bc4f5bdd27acb",
}


class Report:
    def __init__(self):
        self.rows = []

    def check(self, label, problems):
        self.rows.append((label, list(problems)))

    def ok(self):
        return all(not problems for _, problems in self.rows)

    def print(self):
        for no, (label, problems) in enumerate(self.rows, 1):
            print(f"[{'PASS' if not problems else 'FAIL'}] {no:>2}. {label}")
            for problem in problems[:10]:
                print(f"         - {problem}")
            if len(problems) > 10:
                print(f"         - … {len(problems) - 10} sorun daha")
        passed = sum(1 for _, problems in self.rows if not problems)
        print(f"\nToplam: {len(self.rows)} kontrol, {passed} PASS, {len(self.rows) - passed} FAIL")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def expected_split_catalog(before):
    """Görev 25 öncesi katalogdan beklenen sonucu üretir (yalnızca karşılaştırma için)."""
    data = json.loads(json.dumps(before))
    works = {w["id"]: w for w in data["works"]}
    recordings = {r["id"]: r for r in data["recordings"]}
    works["w-0020"].update(title="Öyle Bir Şey", titleStatus="confirmed", workingTitle=None, slug=SLUGS["w-0020"])
    for source, _keep, move, new in SPLITS:
        data["works"].append(dict(works[source], id=new, title=recordings[move]["title"], titleStatus="confirmed",
                                  workingTitle=None, slug=SLUGS[new]))
        recordings[move]["workId"] = new
        recordings[move].pop("lyrics", None)
    data["works"].sort(key=lambda w: w["id"])
    return data


def apply_later_decisions(data):
    """Görev 25'ten sonra onaylanan kayıt videolarını (Görev 36, 40 ve 86), Spotify bağlantılarını (Görev 221)
    ve yenilenen kapak web görsellerini (Görev 225) ekler."""
    data = json.loads(json.dumps(data))
    for recording in data["recordings"]:
        if recording["id"] in VIDEO_DECISIONS:
            recording["videos"] = [{"provider": "youtube", "videoId": VIDEO_DECISIONS[recording["id"]],
                                    "videoType": "official-music-video"}]
        if recording["id"] in SPOTIFY_DECISIONS:
            recording["links"]["spotify"] = SPOTIFY_DECISIONS[recording["id"]]
    for cover in data["covers"]:
        cover.update(COVER_DECISIONS.get(cover["id"], {}).get("source", {}))
        for item in cover["webImages"]:
            if item["path"] in COVER_DECISIONS.get(cover["id"], {}):
                item["bytes"], item["sha256"] = COVER_DECISIONS[cover["id"]][item["path"]]
    data["openIssues"] = [o for o in data["openIssues"] if o["id"] not in CLOSED_OPEN_ISSUES]
    data["updatedAt"] = VIDEO_DECISIONS_UPDATED_AT
    return data


def add_coming_soon(data, catalog):
    """Görev 236/246/249/252: 14 yeni eseri ve kaydını (videolarıyla) kararlardan üretir. Kapak kayıtları (kaynak SHA-256, WebP)
    validate_catalog'da arşiv dosyasıyla doğrulanır (16, 19, 24, 26); burada yalnız güncel katalogdan alınır."""
    data = json.loads(json.dumps(data))
    covers = {c["id"]: c for c in catalog["covers"]}
    for wid, (title, slug, language) in COMING_SOON.items():
        number = wid[2:]
        data["works"].append({"id": wid, "title": title, "titleStatus": "confirmed", "workingTitle": None,
                              "slug": slug, "language": language, "releaseStatus": "unknown",
                              "lyrics": {"status": "published", "file": f"content/lyrics/{wid}.txt"},
                              "story": {"status": "published", "file": f"content/stories/{wid}.txt"}})
        data["recordings"].append({"id": "r-" + number, "workId": wid, "title": title, "versionLabel": None,
                                   "genres": [], "isOriginal": None, "coverId": "c-" + number, "releaseDate": None,
                                   "links": dict(EMPTY_LINKS, other=[]), "videos": video_list(RELEASED_VIDEOS[wid])})
        if "c-" + number in covers:
            data["covers"].append(covers["c-" + number])
    data["updatedAt"] = COMING_SOON_UPDATED_AT
    for work in data["works"]:
        work["addedAt"] = added_at(work["id"])
    # Görev 238: almanca-sarkilar koleksiyonu "Almanca ve İngilizce Şarkılar" oldu; Rise and Shine (w-0076) eklendi.
    for collection in data["collections"]:
        if collection["slug"] == "almanca-sarkilar":
            collection.update(GERMAN_ENGLISH_COLLECTION)
            collection["members"] += [{"workId": w} for w in ("w-0076", "w-0080", "w-0081")]
    data["relations"] += [dict(r) for r in NEXT_POINT_RELATIONS]
    return data


def repo_checks(report, catalog):
    works = {w["id"]: w for w in catalog["works"]}
    recordings = {r["id"]: r for r in catalog["recordings"]}
    covers = {c["id"]: c for c in catalog["covers"]}

    counts = {"Work": (len(works), 82), "Recording": (len(recordings), 82), "CoverAsset": (len(covers), 82)}
    report.check("Katalog: 82 Work, 82 Recording, 82 CoverAsset (68 + Görev 236'da 10 + Görev 246'da 3 + Görev 252'de 1 yeni)",
                 [f"{k}: {got} (beklenen {want})" for k, (got, want) in counts.items() if got != want])

    problems = []
    per_work = {wid: [r["id"] for r in recordings.values() if r["workId"] == wid] for wid in works}
    problems += [f"{wid}: {ids}" for wid, ids in per_work.items() if len(ids) != 1]
    problems += [f"{rid}: eser yok ({r['workId']})" for rid, r in recordings.items() if r["workId"] not in works]
    for source, keep, move, new in SPLITS:
        if per_work.get(source) != [keep] or per_work.get(new) != [move]:
            problems.append(f"{source}/{new}: {per_work.get(source)} / {per_work.get(new)} (beklenen [{keep}] / [{move}])")
        elif works[new]["title"] != recordings[move]["title"] or works[new]["slug"] != SLUGS[new]:
            problems.append(f"{new}: başlık/slug {works[new]['title']!r}/{works[new]['slug']!r}")
    if works["w-0020"]["title"] != recordings["r-0051"]["title"] or works["w-0020"]["slug"] != SLUGS["w-0020"]:
        problems.append("w-0020 başlığı/slug'ı 'Öyle Bir Şey'/'oyle-bir-sey' değil")
    if any(recordings[r]["isOriginal"] is not None or recordings[r]["genres"] for r in ("r-0051", "r-0021")):
        problems.append("Öyle/Böyle kayıtlarında doğrulanmamış isOriginal/tür atanmış (oi-0001)")
    slugs = [w["slug"] for w in works.values() if w["slug"]]
    if len(slugs) != len(set(slugs)):
        problems.append("slug tekrarı var")
    for js in (MUSIC_ROOT / "work" / "work.js", MUSIC_ROOT / "catalog.js"):
        if "DEFAULT_RECORDINGS" in js.read_text(encoding="utf-8"):
            problems.append(f"{js.name}: tek kayıtlı eserlerde DEFAULT_RECORDINGS gereksiz")
    report.check("Eser–kayıt: 82 eserin her birinde tam 1 kayıt; ayrılan 8 eser doğru kayıt, başlık ve slug'da", problems)

    problems = []
    for wid, work in works.items():
        if wid in COMING_SOON:
            continue
        for field, folder in (("lyrics", "lyrics"), ("story", "stories")):
            owner = SHARED_CONTENT.get(wid, wid)
            if work[field] != {"status": "published", "file": f"content/{folder}/{owner}.txt"}:
                problems.append(f"{wid}.{field} = {work[field]}")
    if SHARED_CONTENT != {new: source for source, _k, _m, new in SPLITS}:
        problems.append(f"SHARED_CONTENT Görev 25 kararıyla aynı değil: {SHARED_CONTENT}")
    problems += [f"{rid}: recording.lyrics = {r['lyrics']}" for rid, r in recordings.items() if "lyrics" in r]
    report.check("68 eserin sözü ve hikâyesi yayımlanmış; kendi dosyasına ya da onaylı ortak dosyaya bağlı; "
                 "kayda özel söz yok", problems)

    problems = []
    for wid, (title, slug, language) in COMING_SOON.items():
        rid, cid = "r-" + wid[2:], "c-" + wid[2:]
        work, recording = works.get(wid), recordings.get(rid)
        if work is None or recording is None or cid not in covers:
            problems.append(f"{wid}/{rid}/{cid} katalogda yok")
            continue
        if (work["title"], work["slug"], work["language"], work["titleStatus"], work["releaseStatus"]) !=                 (title, slug, language, "confirmed", "unknown"):
            problems.append(f"{wid}: başlık/slug/dil/durum beklenenden farklı")
        if work["lyrics"] != {"status": "published", "file": f"content/lyrics/{wid}.txt"} or                 work["story"] != {"status": "published", "file": f"content/stories/{wid}.txt"}:
            problems.append(f"{wid}: söz/hikâye Görev 246'da yayımlanmış ve kendi dosyasına bağlı olmalı")
        if (recording["workId"], recording["coverId"], recording["title"], recording["genres"], recording["isOriginal"],
                recording["releaseDate"], recording["versionLabel"]) != (wid, cid, title, [], None, None, None):
            problems.append(f"{rid}: tür/tarih/orijinallik uydurulmamalı")
        if recording["links"] != EMPTY_LINKS or "lyrics" in recording:
            problems.append(f"{rid}: dinleme bağlantısı henüz yok olmalı; kayda özel söz olmamalı")
        if covers[cid]["sourceFileName"] != f"{title}.jpg":
            problems.append(f"{cid}: kaynak kapak {covers[cid]['sourceFileName']!r}")
    report.check("Görev 236/246/249/252: 14 yeni eser — kapak + söz + hikâye; tür/tarih/dinleme bağlantısı boş", problems)

    referenced = {w[f]["file"] for w in works.values() for f in ("lyrics", "story") if w[f]["file"]}
    on_disk = {p.relative_to(MUSIC_ROOT).as_posix() for p in (MUSIC_ROOT / "content").rglob("*") if p.is_file()}
    lyrics = sorted(f for f in on_disk if f.startswith("content/lyrics/"))
    stories = sorted(f for f in on_disk if f.startswith("content/stories/"))
    problems = [f"referanssız: {f}" for f in sorted(on_disk - referenced - set(RETIRED_CONTENT))]
    problems += [f"eksik: {f}" for f in sorted(referenced - on_disk)]
    problems += [f"emekli dosya katalogda bağlı: {f}" for f in sorted(referenced & set(RETIRED_CONTENT))]
    problems += [f"emekli dosya yok veya değişmiş: {f}" for f, h in RETIRED_CONTENT.items()
                 if f not in on_disk or sha256(MUSIC_ROOT / f) != h]
    problems += [f"geçersiz yol: {f}" for f in sorted(on_disk) if not CONTENT_PATH.match(f)]
    if (len(lyrics), len(stories), len(referenced)) != (80, 78, 156):
        problems.append(f"{len(lyrics)} söz / {len(stories)} hikâye dosyası, {len(referenced)} bağlı dosya "
                        "(beklenen 80 / 78, 156)")
    report.check("content/: 80 söz + 78 hikâye dosyası; 156'sı bağlı, 2 eski versiyon sözü değişmeden duruyor", problems)

    problems = []
    for f in sorted(on_disk):
        data = (MUSIC_ROOT / f).read_bytes()
        if data.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{f}: BOM")
        if b"\r" in data:
            problems.append(f"{f}: CR satır sonu")
        if not data.endswith(b"\n") or data.endswith(b"\n\n") or not data.strip():
            problems.append(f"{f}: son satır sonu / boş")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(f"{f}: UTF-8 değil")
    report.check("İçerik dosyaları UTF-8 (BOM'suz), LF, tek son satır sonu, boş değil", problems)

    problems = [f"{f}: değişmiş" for f, h in CONTENT_SHA256.items() if (MUSIC_ROOT / f).is_file() and sha256(MUSIC_ROOT / f) != h]
    problems += [f"{f}: tabloda yok" for f in sorted(on_disk - set(CONTENT_SHA256))]
    problems += [f"{f}: dosya yok" for f in sorted(set(CONTENT_SHA256) - on_disk)]
    report.check("158 onaylı söz/hikâye dosyası bayt bayt aynı (SHA-256)", problems)

    def text(f):
        return (MUSIC_ROOT / f).read_text(encoding="utf-8")
    problems = []
    for source, _keep, _move, new in SPLITS:
        for field in ("lyrics", "story"):
            if works[new][field] != works[source][field]:
                problems.append(f"{new}.{field} ≠ {source}.{field}")
    file, old, corrected = AGLAMA_CORRECTION
    if text(file).count(corrected) != 1 or old in text(file):
        problems.append("Ağlama (w-0001) hikâyesinde onaylı düzeltme yok")
    zodiac = [m["workId"] for c in catalog["collections"] if c["slug"] == "burc-serisi" for m in c["members"]]
    zodiac_stories = {text(f"content/stories/{w}.txt") for w in zodiac}
    if len(zodiac) != 12 or len(zodiac_stories) != 1:
        problems.append(f"burç serisi: {len(zodiac)} eser, {len(zodiac_stories)} farklı hikâye (beklenen 12 / 1)")
    report.check("Ayrılan eser çiftleri aynı söz ve hikâyeyi paylaşıyor; Ağlama düzeltmesi var; "
                 "12 burç eserinde tek ortak hikâye", problems)

    images = {p.relative_to(MUSIC_ROOT).as_posix() for p in (MUSIC_ROOT / "images").glob("*.webp")}
    used = {i["path"] for c in covers.values() for i in c["webImages"]}
    problems = [f"referanssız: {p}" for p in sorted(images - used)] + [f"eksik: {p}" for p in sorted(used - images)]
    problems += [f"{rid}: kapak yok ({r['coverId']})" for rid, r in recordings.items() if r["coverId"] not in covers]
    cover_ids = [r["coverId"] for r in recordings.values()]
    if len(cover_ids) != len(set(cover_ids)):
        problems.append("aynı kapak birden fazla kayda bağlı")
    for p in sorted(images & used):
        head = (MUSIC_ROOT / p).read_bytes()[:12]
        if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
            problems.append(f"{p}: WebP başlığı yok")
    if len(images) != 246:
        problems.append(f"{len(images)} WebP (beklenen 246)")
    report.check("246 WebP geçerli ve kapaklarda referanslı; her kaydın kendi kapağı var", problems)

    report.check("Görev 253: 82 eserin addedAt değeri onaylı tarihlerle aynı",
                 [f"{wid}: {w.get('addedAt')!r}" for wid, w in works.items() if w.get("addedAt") != added_at(wid)])

    ids = [o["id"] for o in catalog["openIssues"]]
    problems = [] if ids == EXPECTED_OPEN_ISSUES else [f"açık konular: {ids}"]
    report.check("Açık konular: 9; oi-0004 (Görev 227) ve oi-0009 kapalı, oi-0001 ve oi-0008 açık", problems)

    # Kayıt videoları onaylı kararlarla birebir: yanlış/eksik/fazla/yinelenen video ya da yanlış kayıt (versiyon) FAIL.
    problems = []
    approved = {rid: (vid,) for rid, vid in VIDEO_DECISIONS.items()}
    approved.update({"r-" + wid[2:]: ids for wid, ids in RELEASED_VIDEOS.items()})
    all_ids = [v for ids in approved.values() for v in ids]
    for rid, recording in sorted(recordings.items()):
        expected = video_list(approved[rid]) if rid in approved else None
        if recording.get("videos") != expected:
            problems.append(f"{rid}: videos = {recording.get('videos')!r}, beklenen {expected!r}")
    problems += [f"{rid}: onaylı kayıt katalogda yok" for rid in approved if rid not in recordings]
    if len(set(all_ids)) != len(all_ids):
        problems.append("onaylı kararlarda yinelenen video kimliği")
    report.check(f"Kayıt videoları onaylı kararlarla birebir ({len(approved)} kayıtta {len(all_ids)} video, sıra "
                 f"dahil); videosuz {len(recordings) - len(approved)} kayıt", problems)


def archive_checks(report, catalog, archive):
    import import_song_archive as isa  # noqa: E402

    reports = archive / "reports"
    # Kaynak belge adıyla değil, onaylı SHA-256 değeriyle bulunur (arşivin incoming/ klasöründe).
    source = next((p for p in sorted((archive / "incoming").glob("*.docx")) if sha256(p) == SOURCE_SHA256), None)
    if source is None:
        report.check("Kaynak Word belgesi onaylı sürüm", ["incoming/ klasöründe onaylı SHA-256 ile .docx bulunamadı"])
        return
    report.check("Kaynak Word belgesi onaylı sürüm", [])
    paragraphs, _ = isa.read_archive(source)
    sections = {s["section"]: s for s in isa.split_sections(paragraphs)[0]}
    task14 = json.loads((reports / "task-14" / "manifest.json").read_text(encoding="utf-8"))["sections"]

    def body(f):
        return (MUSIC_ROOT / f).read_text(encoding="utf-8").rstrip("\n")

    file, old, corrected = AGLAMA_CORRECTION

    def as_imported(f):
        # Görev 21'de aktarılan metin: Ağlama düzeltmesi geri alınarak karşılaştırılır.
        return body(f).replace(corrected, old) if f == file else body(f)
    manifest = json.loads((reports / "task-21" / "content-import-manifest.json").read_text(encoding="utf-8"))
    problems = [e["file"] for e in manifest["lyrics"] + manifest["stories"]
                if e["file"] not in BLANK_COLLAPSED + STORY_REWRITTEN
                and hashlib.sha256(as_imported(e["file"]).encode("utf-8")).hexdigest() != e["sha256"]]
    if len(manifest["lyrics"]) + len(manifest["stories"]) != 130:
        problems.append("Görev 21 manifesti 130 kayıt içermiyor")
    aglama = next(e["source_section"] for e in task14 if e["work_id"] == "w-0001")
    word_story = sections[aglama]["story"]
    if old not in word_story or body(file) != word_story.replace(old, corrected):
        problems.append("Ağlama hikâyesi Word metninden yalnızca onaylı ifadeyle ayrılmıyor")
    report.check("130 dosya Görev 21 aktarım manifestiyle aynı; farklar yalnız onaylı: Ağlama düzeltmesi, fazla boş "
                 "satırlar (Görev 248), Çekip Gittin hikâyesi (Görev 249)",
                 problems)

    s = sections
    problems = [k for k, ok in {
        "w-0056 = bölüm 41": body("content/lyrics/w-0056.txt") == s[41]["lyrics"],
        "r-0058 (eski, bağlı değil) = bölüm 45": isa.collapse_blank_lines(body("content/lyrics/r-0058.txt")) == s[45]["lyrics"],  # eski dosya özgün hâliyle korunur (Görev 248 kapsamı dışı)
        "w-0061 = bölüm 34": body("content/lyrics/w-0061.txt") == s[34]["lyrics"],
        "r-0065 (eski, bağlı değil) = bölüm 22": body("content/lyrics/r-0065.txt") == s[22]["lyrics"],
        "w-0014 = bölüm 3 = bölüm 38": body("content/lyrics/w-0014.txt") == s[3]["lyrics"] == s[38]["lyrics"],
        "w-0020 = bölüm 55 = bölüm 56": body("content/lyrics/w-0020.txt") == s[55]["lyrics"] == s[56]["lyrics"],
        "w-0020 hikâye = Akustik bölüm 55": body("content/stories/w-0020.txt") == s[55]["story"],
    }.items() if not ok]
    report.check("Ayrılan eserlerin ortak söz/hikâyesi ve eski versiyon sözleri Word bölümleriyle birebir", problems)

    overrides = {o["work_id"]: o["story_text"] for o in
                 json.loads((reports / "task-20" / "approved-story-overrides.json").read_text(encoding="utf-8"))["overrides"]}
    v3 = (reports / "task-19" / "sonsuzakadar-public-story-v3.txt").read_text(encoding="utf-8").rstrip("\n")
    problems = [wid for wid, story in overrides.items() if body(f"content/stories/{wid}.txt") != story]
    # v3 ile birebir eşitlik, gizlilik için çıkarılan ifadelerin bulunmadığını da kanıtlar (ifadeler burada tekrarlanmaz).
    if body("content/stories/w-0052.txt") != v3:
        problems.append("w-0052 ≠ v3")
    if "giderken  Döşmealtı" not in body("content/stories/w-0019.txt") or "be kamu spotu" not in body("content/stories/w-0019.txt"):
        problems.append("w-0019 özgün yazım (çift boşluk / 'be kamu spotu') yok")
    report.check("Onaylı düzeltilmiş hikâyeler: w-0052 v3, w-0010, w-0019, w-0041", problems)

    problems = [f for f, name in (("content/lyrics/w-0025.txt", "cok-sevince-insani-final-lyrics.txt"),
                                  ("content/stories/w-0025.txt", "cok-sevince-insani-final-story.txt"))
                if (MUSIC_ROOT / f).read_bytes() != (reports / "task-20" / name).read_bytes()]
    report.check("Çok Sevince İnsanı (w-0025) Görev 20 son dosyalarıyla bayt bayt aynı", problems)

    zodiac = [m["workId"] for c in catalog["collections"] if c["slug"] == "burc-serisi" for m in c["members"]]
    problems = [w for w in zodiac if body(f"content/stories/{w}.txt") != isa.ZODIAC_STORY]
    if body("content/lyrics/w-0017.txt") != s[54]["lyrics"] or body("content/stories/w-0017.txt") != s[54]["story"]:
        problems.append("w-0017 Word bölüm 54 ile aynı değil")
    report.check("Burç serisi ortak hikâyesi (12) ve Biten Sadece Zaman (w-0017) Word ile birebir", problems)

    special = {"w-0056", "w-0061", "w-0021", "w-0025"}
    problems = [e["work_id"] for e in task14
                if e["work_id"] not in special and body(f"content/lyrics/{e['work_id']}.txt") != s[e["source_section"]]["lyrics"]]
    last = s[39]["lyrics"].split("\n")[-1]
    if body("content/stories/w-0021.txt") != last or last in body("content/lyrics/w-0021.txt"):
        problems.append("w-0021 son satırı hikâyede değil")
    report.check("Diğer eserlerin sözleri Word bölümleriyle birebir; w-0021 ayrımı korunuyor", problems)

    # Görev 25 öncesi yedek (Görev 24'te 19/19 doğrulanan durum) + ayırma kararı = güncel katalog.
    before_path = archive / "backups" / "task-25" / "v2" / "music" / "data" / "catalog.json"
    problems = []
    if sha256(before_path) != TASK25_BACKUP_CATALOG_SHA256:
        problems.append("Görev 25 yedek kataloğu beklenen sürüm değil")
    expected = apply_later_decisions(expected_split_catalog(json.loads(before_path.read_text(encoding="utf-8"))))
    expected = add_coming_soon(expected, catalog)
    problems += [key for key in sorted(set(expected) | set(catalog)) if expected.get(key) != catalog.get(key)]
    report.check("Katalog = Görev 25 öncesi yedek + ayırma kararı + onaylı 49 eski ve 16 yeni video "
                 "+ 6 onaylı Spotify bağlantısı + yenilenen Biliyorum ve Anneler Günü kapakları + 13 yeni eser ve videoları "
                 "(Görev 236/246/249) (başka fark yok)",
                 problems)

    backup = {}
    for line in (archive / "backups" / "task-21" / "v2-sha256-manifest.txt").read_text(encoding="utf-8").strip().splitlines():
        digest, path = line.split(" *", 1)
        backup[path.strip()] = digest.strip()
    webp = {p: h for p, h in backup.items() if p.startswith("v2/music/images/") and p.endswith(".webp")}
    replaced = {"v2/music/" + p: v[1] for items in COVER_DECISIONS.values() for p, v in items.items() if p != "source"}
    problems = [p for p, h in webp.items() if sha256(REPO_ROOT / p) != replaced.get(p, h)]
    problems += [f"{p}: yedekte yok" for p in replaced if p not in webp]
    if len(webp) != 204:
        problems.append(f"yedekte {len(webp)} WebP")
    report.check(f"204 WebP Görev 21 yedek manifestiyle bayt bayt aynı ({len(replaced)} yenilenen kapak "
                 "görseli Görev 225 kararıyla)", problems)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--archive", type=Path, help="UNAL_MUSIC_ARCHIVE klasörü (kaynak Word, onaylı metinler, yedekler)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    catalog = json.loads((MUSIC_ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    report = Report()
    repo_checks(report, catalog)
    if args.archive:
        archive_checks(report, catalog, args.archive)
    else:
        print("Not: --archive verilmedi; Word ve onaylı metin karşılaştırmaları atlandı.\n")
    report.print()
    return 0 if report.ok() else 1


if __name__ == "__main__":
    sys.exit(main())
