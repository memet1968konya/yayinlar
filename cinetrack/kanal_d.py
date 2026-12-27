"""Full-episode catalogue for ECHO TV. Keep episode IDs stable across refreshes."""
import html, json, re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote, urljoin

SITE='https://www.kanald.com.tr'
ROOT=Path(__file__).parent/'liste'
DB=ROOT/'kanald.json'
LEGACY={'daha-17','karakuyu','uzak-sehir','susuz-yaz','guller-ve-gunahlar','arka-sokaklar'}
PRIORITY={'esref-ruya':[1,14],'zalim-istanbul':[1,10]}
def read(path):
    with urlopen(SITE+quote(path,safe='/%?=&,-'),timeout=25) as r:
        return html.unescape(r.read(4000000).decode('utf-8-sig'))

def catalogue():
    shows={}
    for path in ['/diziler','/diziler/arsiv']:
        first=read(path)
        count=max([1]+list(map(int,re.findall(r'href="\?page=(\d+)',first))))
        for i in range(1,count+1):
            doc=first if i==1 else read(path+f'?page={i}&orderby=Order desc, IxName asc')
            for slug,body in re.findall(r'<a href="/([a-z0-9-]+)"[^>]*class="poster-card"[^>]*>(.*?)</a>',doc,re.S):
                name=re.search('alt="([^"]+)"',body)
                if name:shows[slug]=name[1].strip()
    return shows

def cards(doc):
    for path,body in re.findall(r'<a href="([^"]+)"[^>]*card-type="video"[^>]*>(.*?)</a>',doc,re.S):
        path=path.replace('\u200b','').strip()
        if not path.startswith('/') or path.startswith('//') or 'bolum' not in path or any(x in path for x in ('fragman','ozetler','ozel-klip','yeni-baslayanlar')):continue
        label=(re.findall('alt="([^"]*)"',body)+[''])[0]
        m=re.search(r'(\d+)\s*\.?\s*Bölüm',label,re.I) or re.search(r'[-/](\d+)-bolum',path)
        n=int(m[1]) if m else 1 if 'ilk-bolum' in path else 0
        if not n:
            try:
                n=int(re.search(r'data-episode-number="(\d+)"',read(path))[1])
            except Exception:continue
        if n:yield n,path

def episodes(slug,title,old):
    base='/'+slug+'/bolumler'
    try:doc=read(base)
    except Exception:
        if old and old[1]:raise
        doc=''
    last=max([1]+list(map(int,re.findall(r'href="\?page=(\d+)',doc))))
    pages={}
    for i in range(1,last+1):
        block=doc if i==1 else read(base+f'?page={i}&orderby=StartDate desc,EpisodeNumber desc')
        for n,path in cards(block):
            if path.startswith('/'+slug+'/'):pages.setdefault(n,path)
    if not pages or len(pages)<max(pages):
        for suffix in ('?orderby=EpisodeNumber%20asc','?orderby=StartDate%20asc,EpisodeNumber%20asc'):
            try:
                first=read(base+suffix)
                total=max([1]+list(map(int,re.findall(r'href="\?page=(\d+)',first))))
                for i in range(1,min(30,total)+1):
                    block=first if i==1 else read(base+suffix+f'&page={i}')
                    for n,path in cards(block):
                        if path.startswith('/'+slug+'/') and '/bolum' in path:pages.setdefault(n,path)
                if pages and len(pages)==max(pages):break
            except Exception as e:print('::warning::',slug,type(e).__name__)
        if not pages:print('::warning::',slug,'No full episodes found')
        else:print(slug,'gaps',sorted(set(range(1,max(pages)+1))-pages.keys()))
    if not pages:return old
    starts=set(PRIORITY.get(slug,[1]))
    count=max([1]+list(map(int,re.findall('seasonCount=(\\d+)',doc))))
    for s in range(1,count):
        part=read(base+f'?activeSeasonNumber={s}&seasonCount={count}')
        nums=[n for n,path in cards(part)]
        if not nums:continue
        # Ignore isolated featured videos placed ahead of the actual season.
        runs=[]
        for n in sorted(set(nums)):
            if not runs or n-runs[-1][-1]>3:runs.append([])
            runs[-1].append(n)
        end=max(runs,key=len)[-1]
        if end<max(pages):starts.add(end+1)
    for num,path in pages.items():
        if 'yeni-sezon' in path:starts.add(num)
    if slug=='sihirli-annem':starts={1,22,66,108}
    starts=sorted(starts)
    entries=dict(old[1]) if old else {}
    for n,path in pages.items():
        season=sum(x<=n for x in starts)
        local=n-starts[season-1]+1
        entries[str(n)]=[season,local,path]
    return [title,entries]

def direct(slug,title,entries):
    dest=ROOT/(slug+'.m3u')
    saved={}
    if dest.exists():
        saved={int(n):url for n,url in re.findall(r'-s\d+e(\d+)"[^\n]*\n([^\n]+)',dest.read_text())}
    def update(n):
        page=entries[str(n)][2]
        try:
            doc=read(page)
            if int(re.search(r'data-episode-number="(\d+)"',doc)[1])!=n:return
            src=re.search(r'"contentUrl"\s*:\s*"([^"]+)"',doc)[1]
            url=urljoin('https://kanaldvod.duhnet.tv/',src).replace('http://kanaldvod.', 'https://kanaldvod.')
            if not re.fullmatch(r'https://kanaldvod\.duhnet\.tv/[\w./=-]+\.m3u8',url):return
            with urlopen(url,timeout=25) as r:
                body=r.read(100000)
                if body.startswith(b'#EXTM3U') and b'#EXT-X-STREAM-INF' in body:saved[n]=url
        except Exception as exc:print('::warning::',slug,n,type(exc).__name__)
    slot=int(datetime.now(timezone.utc).timestamp()//1800)%48
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(update,[int(n) for n in entries if int(n) not in saved or int(n)%48==slot]))
    rows=['#EXTM3U']
    for n,url in sorted(saved.items()):
        if str(n) not in entries:continue
        season,local,_=entries[str(n)]
        rows.extend([f'#EXTINF:-1 tvg-id="{slug}-s{season:02}e{n:02}" group-title="{title}",{title} {season}. Sezon {local}. Bölüm',url])
    if len(rows)>1:dest.write_text('\n'.join(rows)+'\n')

def run():
    ROOT.mkdir(exist_ok=True)
    data=json.loads(DB.read_text()) if DB.exists() else {}
    names=catalogue()
    if not names:raise RuntimeError('No titles')
    slot=int(datetime.now(timezone.utc).timestamp()//1800)%48
    jobs=[slug for i,slug in enumerate(names) if slug not in LEGACY and
          (i<17 or i%48==slot or (slug in data and len(data[slug][1])<max(map(int,data[slug][1]),default=0) and i%6==slot%6) or slug not in data or not data[slug][1])]
    def job(slug):
        try:return slug,episodes(slug,names[slug],data.get(slug))
        except Exception as e:
            print('::warning::',slug,type(e).__name__)
            return slug,None
    with ThreadPoolExecutor(4) as pool:
        for slug,record in pool.map(job,jobs):
            if record:data[slug]=record
            elif slug not in data:data[slug]=[names[slug],{}]
    if not any(row[1] for row in data.values()):raise RuntimeError('No episodes')
    for slug in PRIORITY:
        if slug in data:direct(slug,*data[slug])
    DB.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
    print('Shows:',len(data),'episodes:',sum(len(v[1]) for v in data.values()))
if __name__=='__main__':run()
