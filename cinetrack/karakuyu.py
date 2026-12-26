from pathlib import Path
import html
import re
from urllib.request import urlopen
from urllib.parse import urljoin


from concurrent.futures import ThreadPoolExecutor


INDEX = "https://www.kanald.com.tr/karakuyu/bolumler"
LIST = Path(__file__).parent / "liste/tv.m3u"
PREFIX = '#EXTINF:-1 tvg-id="karakuyu-s'


def discover():
    pending = {INDEX}
    seen, pages = set(), set()
    while pending and len(seen) < 100:
        url = pending.pop()
        seen.add(url)
        try:
            body = read(url).decode()
        except OSError:
            if url == INDEX:
                raise
            print("::warning::Index unavailable", url)
            continue
        for link, attrs in re.findall(r'<a\s+href="([^"]+)"([^>]*)>', body):
            link = urljoin(url, html.unescape(link)).replace(' ', '%20')
            if not link.startswith("https://www.kanald.com.tr/karakuyu"):
                continue
            if 'card-type="video"' in attrs:
                pages.add(link)
            elif link.startswith(INDEX+'?') and re.search(r'[?&](page|activeSeasonNumber)=\d+', link) and link not in seen:
                if '?page=1&' in link or ('activeSeasonNumber=1&seasonCount=1' in link):
                    continue
                pending.add(link)
    return pages


def update(text, entries):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "#EXTM3U":
        raise ValueError("Invalid playlist")
    old = {}
    keep = []
    it = iter(lines)
    for line in it:
        if line.startswith(PREFIX):
            old[line] = next(it)
        else:
            keep.append(line)
    old.update(entries)
    for title in sorted(old, key=lambda x: tuple(map(int, re.search(r'-s(\d+)e(\d+)', x).groups()))):
        keep.extend([title, old[title]])
    return "\n".join(keep) + "\n"


def read(url, limit=4000000):
    if not url.startswith('https://www.kanald.com.tr/karakuyu') and not re.fullmatch(r"https://kanaldvod\.duhnet\.tv/[\w./=-]+", url):
        raise ValueError("Unexpected or signed URL")
    with urlopen(url, timeout=25) as response:
        return response.read(limit)


def resolve(PAGE):
    page = html.unescape(read(PAGE).decode())
    target = re.search(r'"contentUrl"\s*:\s*"(https://kanaldvod\.duhnet\.tv/[^"]*karakuyu[^"]*\.m3u8)"', page)[1]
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
    ep = int(re.search(r'data-episode-number="(\d+)"', page)[1])
    season = re.search(r'data-season-number="(\d+)"', page)
    n = int(season[1]) if season else 1
    folder = LIST.parent / "karakuyu"
    folder.mkdir(exist_ok=True)
    lines = [line if line.startswith("#") or not line else urljoin(target, line) for line in master.splitlines()]
    if any("?" in line or "sec2(" in line or "URI=" in line for line in lines):
        raise ValueError("Unexpected master URL")
    (folder / f"s{n:02}e{ep:02}.m3u8").write_text("\n".join(lines)+"\n")
    return (PREFIX + f'{n:02}e{ep:02}" group-title="Kanal D Dizileri",Karakuyu {ep}. Bölüm', target)



def series_list():
    root = "https://raw.githubusercontent.com/memet1968konya/yayinlar/main/cinetrack/liste/"
    rows = ["#EXTM3U"]
    files = []
    for path in (LIST.parent / "karakuyu").glob("s*e*.m3u8"):
        m = re.fullmatch(r"s(\d+)e(\d+)", path.stem)
        if m:
            files.append((int(m[1]), int(m[2]), path))
    for season, episode, path in sorted(files):
        rows += [f'#EXTINF:-1 tvg-id="karakuyu-{path.stem}" group-title="Dizi",Karakuyu {season}. Sezon {episode}. Bölüm',
                 root + "karakuyu/" + path.name]
    if files:
        (LIST.parent / "karakuyu.m3u").write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    pages = discover()
    print("Bölüm sayfası", len(pages), flush=True)
    found = {}
    with ThreadPoolExecutor(3) as pool:
        for page, task in [(p, pool.submit(resolve, p)) for p in sorted(pages)]:
            try:
                title, url = task.result()
                found[title] = url
            except Exception as exc:
                print("::warning::", page, type(exc).__name__)
    if not found:
        raise RuntimeError("Hiçbir bölüm doğrulanamadı")
    LIST.write_text(update(LIST.read_text(), found))
    series_list()
