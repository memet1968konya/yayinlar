"""Kanal D Uzak Şehir. Keep only public unsigned HLS manifests."""
import html
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

INDEX = "https://www.kanald.com.tr/uzak-sehir/bolumler"
BASE = "https://raw.githubusercontent.com/memet1968konya/yayinlar/main/cinetrack/liste/"
OUT = Path(__file__).resolve().parent / "liste"
SHOW = OUT / "uzak-sehir"


def read(url):
    with urlopen(url, timeout=30) as resp:
        return resp.read(4000000).decode("utf-8-sig")


def discover():
    todo = {INDEX}
    seen, pages = set(), {}
    starts = {1, 29, 64}
    while todo and len(seen) < 100:
        link = todo.pop()
        seen.add(link)
        doc = html.unescape(read(link))
        for nxt in re.findall(r'href="(\?page=\d+[^"]*)"', doc):
            url = INDEX + nxt.replace(" ", "%20")
            if not nxt.startswith("?page=1&") and url not in seen:
                todo.add(url)
        for path, body in re.findall(r'<a href="([^"]+)"[^>]*card-type="video"[^>]*>(.*?)</a>', doc, re.S):
            if not path.startswith("/uzak-sehir"):
                continue
            match = re.search(r'(\d+)\.\s*Bölüm', body, re.I)
            n = int(match[1]) if match else 1 if "ilk-bolum" in path else 0
            if n:
                pages[n] = urljoin(INDEX, path)
                if "yeni-sezon" in path:
                    starts.add(n)
    if not pages:
        raise ValueError("No episode cards")
    return {n: (sum(i <= n for i in starts), url) for n, url in pages.items()}


def build(n, source, manifest):
    if not manifest.startswith("#EXTM3U") or "#EXT-X-STREAM-INF" not in manifest:
        raise ValueError("Missing video variants")
    out = []
    for line in manifest.splitlines():
        if line and not line.startswith("#"):
            line = urljoin(source, line)
            if not re.fullmatch(r"https://kanaldvod\.duhnet\.tv/[\w./=-]+\.m3u8", line):
                raise ValueError("Unrecognized variant")
        if "URI=" in line or "?" in line:
            raise ValueError("Unexpected URL")
        out.append(line)
    if not any(x.startswith("https://") for x in out):
        raise ValueError("Empty playlist")
    return "\n".join(out) + "\n"


def resolve(item):
    n, (season, page) = item
    path = SHOW / f"s{season:02}e{n:02}.m3u8"
    try:
        doc = html.unescape(read(page))
        if int(re.search(r'data-episode-number="(\d+)"', doc)[1]) != n:
            raise ValueError("Episode mismatch")
        url = re.search(r'"contentUrl"\s*:\s*"(https://kanaldvod\.duhnet\.tv/[\w./=-]+\.m3u8)"', doc)[1]
        path.write_text(build(n, url, read(url)))
    except Exception as exc:
        print(f"::warning::Episode {n}: {type(exc).__name__}")


def catalog():
    found = {}
    for p in SHOW.glob("s*e*.m3u8"):
        s, n = map(int, re.fullmatch(r"s(\d+)e(\d+)", p.stem).groups())
        found[n] = (s, p)
    if not found:
        raise ValueError("Empty archive")
    rows = ["#EXTM3U"]
    for n, (s, p) in sorted(found.items()):
        rows += [f'#EXTINF:-1 tvg-id="uzak-sehir-{p.stem}" group-title="Uzak Şehir",Uzak Şehir {s}. Sezon {n}. Bölüm',
                 BASE + "uzak-sehir/" + p.name]
    (OUT / "uzak-sehir.m3u").write_text("\n".join(rows) + "\n")
    return found


if __name__ == "__main__":
    from datetime import datetime, timezone
    SHOW.mkdir(parents=True, exist_ok=True)
    pages = discover()
    # Refresh the latest and missing episodes every run, older ones in rotation.
    slot = int(datetime.now(timezone.utc).timestamp() // 1800) % 24
    jobs = [(n, (s, u)) for n, (s, u) in pages.items()
            if n >= max(pages)-1 or n % 24 == slot or not (SHOW / f"s{s:02}e{n:02}.m3u8").exists()]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(resolve, jobs))
    saved = catalog()
    missing = sorted(set(range(1, max(pages)+1)) - saved.keys())
    print("Bölüm:", len(saved), "Eksik:", missing)
    if missing:
        print("::warning::Missing episodes: " + str(missing))
