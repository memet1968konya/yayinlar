"""Kanal D full episodes. Preserve known streams during network failures."""
import html
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urljoin

OUT = Path(__file__).parent / 'liste'
SHOWS = {
    'susuz-yaz': ('Susuz Yaz', [1]),
    'guller-ve-gunahlar': ('Güller ve Günahlar', [1,33]),
    'arka-sokaklar': ('Arka Sokaklar', [1,44,87,126,167,210,251,294,337,377,409,448,486,522,557,595,633,639,681,718])
}
SITE = 'https://www.kanald.com.tr'
CDN = 'https://kanaldvod.duhnet.tv/'
SAFE = re.compile(r'https://(?:kanaldvod\.duhnet\.tv/[\w./=-]+\.m3u8|(?:kanaldvod|cdn)\.duhnet\.tv/[\w./=-]+\.mp4)')


def read(url):
    with urlopen(url, timeout=30) as r:
        return r.read(4000000).decode('utf-8-sig')


def pages(slug):
    base = SITE+'/'+slug+'/bolumler'
    doc = html.unescape(read(base))
    last = max([1]+[int(x) for x in re.findall(r'href="\?page=(\d+)', doc)])
    docs = [doc]
    for i in range(2, last+1):
        try:
            docs.append(html.unescape(read(base+f'?page={i}&orderby=StartDate%20desc,EpisodeNumber%20desc')))
        except Exception as e:
            print('::warning::',slug,i,type(e).__name__)
    result = {}
    starts = set(SHOWS[slug][1])
    for body in docs:
        for path,card in re.findall(r'<a href="([^"]+)"[^>]*card-type="video"[^>]*>(.*?)</a>',body,re.S):
            if not path.startswith('/'+slug):
                continue
            match = re.search(r'(\d+)\s*\.?\s*Bölüm',card,re.I) or re.search(r'-(\d+)-bolum',path)
            n = int(match[1]) if match else 1 if 'ilk-bolum' in path else 0
            if n:
                result[n] = SITE+path
                if 'yeni-sezon' in path:
                    starts.add(n)
    if not result:
        raise ValueError('No episodes')
    return result, starts


def resolve(job):
    n,page = job
    try:
        doc = html.unescape(read(page))
        if int(re.search(r'data-episode-number="(\d+)"',doc)[1]) != n:
            # Some old cards have an incorrect player episode number.
            # Only trust the fallback when the indexed URL and both titles agree.
            if not (f'-{n}-bolum' in page and
                    re.search(rf'<title>[^<]*?\b{n}\. Bölüm',doc) and
                    re.search(rf'data-title="[^"]*?\b{n}\. Bölüm',doc)):
                raise ValueError('Episode mismatch')
        source = re.search(r'"contentUrl"\s*:\s*"([^"]+)"',doc)[1]
        url = urljoin(CDN,source).replace('http://kanaldvod.duhnet.tv/',CDN)
        if not SAFE.fullmatch(url):
            raise ValueError('Unexpected URL')
        if url.endswith('.mp4'):
            with urlopen(Request(url,headers={'Range':'bytes=0-63'}),timeout=30) as resp:
                if resp.read(32)[4:8] != b'ftyp':
                    raise ValueError('Missing MP4')
            return n,url
        manifest = read(url)
        if not manifest.startswith('#EXTM3U') or '#EXT-X-STREAM-INF' not in manifest:
            raise ValueError('Missing video')
        return n,url
    except Exception as e:
        print('::warning::',page,type(e).__name__)
        return n,None


def write(slug, entries, starts):
    title = SHOWS[slug][0]
    rows = ['#EXTM3U']
    for n,url in sorted(entries.items()):
        s = sum(x<=n for x in starts)
        rows.extend([f'#EXTINF:-1 tvg-id="{slug}-s{s:02}e{n:02}" group-title="{title}",{title} {s}. Sezon {n}. Bölüm',url])
    if entries:
        OUT.mkdir(exist_ok=True)
        (OUT/(slug+'.m3u')).write_text('\n'.join(rows)+'\n')


def refresh(slug):
    cards, starts = pages(slug)
    target = OUT/(slug+'.m3u')
    old = target.read_text() if target.exists() else ''
    saved = {int(n):u for n,u in re.findall(r'-s\d+e(\d+)"[^\n]*\n([^\n]+)',old) if SAFE.fullmatch(u)}
    slot = int(datetime.now(timezone.utc).timestamp()//1800)%96
    jobs = [(n,url) for n,url in sorted(cards.items(),reverse=True)
            if n not in saved or n>=max(cards)-1 or n%96==slot]
    with ThreadPoolExecutor(5) as pool:
        for n,url in pool.map(resolve,jobs):
            if url:
                saved[n]=url
    write(slug,saved,starts)
    print(slug,len(saved),'missing',sorted(set(range(1,max(cards)+1))-saved.keys()))
    if set(cards)-saved.keys():
        print('::warning::',slug,'unavailable:',sorted(set(cards)-saved.keys()))
    if not saved or (jobs and len(jobs) > 3 and all(n not in saved for n,_ in jobs)):
        raise ValueError('No valid URLs')


if __name__=='__main__':
    failed=[]
    for slug in SHOWS:
        try:
            refresh(slug)
        except Exception as exc:
            print('::warning::',slug,str(exc))
            failed.append(slug)
    if failed:
        raise SystemExit(1)
