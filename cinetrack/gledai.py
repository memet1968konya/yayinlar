"""Public Gledai HLS discovery. Never publish session URLs."""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor

SITE='https://www.gledaitv.live/'
MIRROR='https://cdn.bulgariatv.workers.dev/'
GROUP='Gledai TV'
class Links(HTMLParser):
    def __init__(self,body):
        super().__init__()
        self.links=[]
        self.title=''
        self.heading=False
        self.feed(body)
    def handle_starttag(self,tag,attrs):
        if tag=='h1': self.heading=True
        if tag in ('a','iframe','video','source'):
            d=dict(attrs)
            self.links.append(d.get('src') or d.get('href') or '')
    def handle_endtag(self,tag):
        if tag=='h1': self.heading=False
    def handle_data(self,data):
        if self.heading:self.title+=data

def name(s):
    return re.sub(r'[^a-z0-9а-я]','',s.lower())

def collect(get,parse,seed,backup=False,previous=""):
    def read(u):
        try:return get(u)
        except Exception:return ''
    def direct(page):
        body=read(page)
        doc=Links(body)
        if not doc.title.strip():return
        for link in doc.links:
            frame=urljoin(page,link)
            if re.fullmatch(r'https://cdn\.gledaitv\.live/embed\.php\?my=[\w-]+',frame):
                body+='\n'+read(frame)
        candidates=re.findall(r"""https://(?:cdn\d+\.stgledai\.org|cdn\.gledaitv\.live)/[a-zA-Z0-9_./-]+\.m3u8(?=["'\s])""",body)
        for u in dict.fromkeys(candidates):
            if read(u).lstrip().startswith('#EXTM3U'):
                return (doc.title.strip(),GROUP,u)
    found={}
    home=read(SITE)
    pages=set()
    def scan(s):
        for x in Links(s).links:
            u=urljoin(SITE,x)
            if re.fullmatch(re.escape(SITE)+r'watch-tv/\d+/[\w-]+/?',u): pages.add(u)
    scan(home)
    if pages or 'category/' in home:
        cats={urljoin(SITE,x) for x in Links(home).links}
        for c in sorted(cats):
            if re.fullmatch(re.escape(SITE)+r'category/[\w-]+',c): scan(read(c))
        with ThreadPoolExecutor(3) as pool:
            for row in pool.map(direct,sorted(pages)[:180]):
                if row:found[name(row[0])]=row
    n=len(found)
    if backup:
        allowed={u:t for t,g,u in parse(seed) if g==GROUP and u.startswith(MIRROR)}
        # Keep the last published set if the mirror is broadly unreachable.
        old={u for t,g,u in parse(previous) if g==GROUP and u in allowed}
        def valid(u):
            new=u not in old
            for _ in range(3):
                if not u.startswith(MIRROR):return False
                body=read(u).strip()
                if not body.startswith('#EXTM3U'):return False
                if new and 'CODECS=' in body and not re.search(r'mp4a|ac-3|opus|AUDIO=',body,re.I):
                    return False
                if '#EXTINF:' in body:
                    return any(x and not x.startswith('#') for x in body.splitlines())
                links=[x for x in body.splitlines() if x and not x.startswith('#')]
                if not links:return False
                u=urljoin(u,links[0])
            return False
        with ThreadPoolExecutor(5) as pool:
            good={u for u,ok in zip(allowed,pool.map(valid,allowed)) if ok}
        if len(good)<len(old)*.8:
            good.update(old)
        for u,t in allowed.items():
            if u in good:found.setdefault(name(t),(t,GROUP,u))
    return list(found.values()),n
