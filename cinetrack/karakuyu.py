from pathlib import Path
import html
import re
from urllib.request import urlopen
from urllib.parse import urljoin

PAGE = "https://www.kanald.com.tr/karakuyu-ilk-bolum"
META = '#EXTINF:-1 tvg-id="karakuyu-s01e01" group-title="Kanal D Dizileri",Karakuyu 1. Bölüm'
LIST = Path(__file__).parent / "liste/tv.m3u"


def merge(text, target):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "#EXTM3U":
        raise ValueError("Invalid playlist")
    if META in lines:
        lines[lines.index(META) + 1] = target
    else:
        lines += [META, target]
    return "\n".join(lines) + "\n"


def read(url, limit=4000000):
    if url != PAGE and not re.fullmatch(r"https://kanaldvod\.duhnet\.tv/[\w./=-]+", url):
        raise ValueError("Unexpected or signed URL")
    with urlopen(url, timeout=25) as response:
        return response.read(limit)


def resolve():
    page = html.unescape(read(PAGE).decode())
    target = re.search(r'"contentUrl"\s*:\s*"(https://kanaldvod\.duhnet\.tv/[^"]*karakuyu_bolum_1[^"]*\.m3u8)"', page)[1]
    master = read(target).decode()
    if not master.startswith("#EXTM3U") or "#EXT-X-STREAM-INF" not in master:
        raise ValueError("Missing master")
    variant = urljoin(target, next(x for x in master.splitlines() if x and not x.startswith("#")))
    media = read(variant).decode()
    if "#EXT-X-ENDLIST" not in media or "#EXTINF:" not in media:
        raise ValueError("Missing VOD")
    first = next(x for x in media.splitlines() if x and not x.startswith("#"))
    data = read(urljoin(variant, first), 564)
    if data[::188] != b"GGG":
        raise ValueError("Invalid MPEG-TS")
    return target


if __name__ == "__main__":
    LIST.write_text(merge(LIST.read_text(), resolve()))
