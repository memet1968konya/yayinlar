from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import html,json,re,time
base='https://www.atv.com.tr'
file=Path('cinetrack/liste/atv.json')
db=json.loads(file.read_text()) if file.exists() else {}
def get(path):
    with urlopen(base+path,timeout=14) as r:
        return html.unescape(r.read(5000000).decode('utf-8-sig','replace'))
def links(doc):
    for url,body in re.findall(r'''<a\b[^>]*?\bhref=["']([^"']+)["'][^>]*>(.*?)</a>''',doc,re.I|re.S):
        u=urlsplit(url)
        if u.netloc and u.netloc!='www.atv.com.tr':continue
        txt=' '.join(re.sub('<[^>]+>',' ',body).split())
        yield u.path.strip('/'),txt,body
def names():
    for path in ['/eski-diziler','/diziler']:
        doc=get(path)
        doc=re.split(r'<main\b',doc,flags=re.I)[-1].split('</main>')[0]
        print(path,[(u,t[:36]) for u,t,_ in list(links(doc))[:12]])
        for k,t,b in links(doc):
            if not re.fullmatch('[a-z0-9-]+',k) or k in ('diziler','eski-diziler','programlar','canli-yayin','yayin-akisi','atv-haber','dizi-tv'):continue
            if not t:continue
            if path=='/diziler' and not t.startswith('İZLE '):continue
            if path=='/eski-diziler' and (not t.isupper() or t.startswith('İZLE ') or t in ('HAKKINDA','TÜMÜ','CANLI TV İZLE')):continue
            t=re.sub(r'^İZLE\s+','',t)
            t=re.sub(r'\s+\S+ - \d\d:\d\d.*','',t)
            yield k,t,path=='/diziler'
def scan(k):
    time.sleep(.28)
    try:
        doc=get('/'+k+'/bolumler')
        if k=='kurulus-osman':
            print('example',[(u,t[:32]) for u,t,_ in links(doc) if u.startswith(k)][:12])
            print('options',re.findall(r'<option[^>]*>[^<]*',doc)[:12])
            print('paging',re.findall(r'.{0,30}(?:[Pp]ageSize|[Pp]ageCount|[Ss]easonId|[Ll]oadMore|[Tt]otalCount).{0,50}',doc)[:10])
        for u,t,b in links(doc):
            if not u.startswith(k+'/') or not u.endswith('/izle'):continue
            n=re.search(r'/(?:[\w-]*?-)?(\d+)-bolum(?:-[\w-]+)?/izle$',u)
            if n and not re.search('fragman|ozet|sahne|klip',u):db[k]['ep'][str(int(n[1]))]=u
    except Exception as e: print('Skipped',k,type(e).__name__)
found={k:(t,c) for k,t,c in names()}
print('names',len(found),list(found)[:10],list(found)[-12:])
if len(found)<100:raise ValueError('Missing archive')
for k,(t,c) in found.items():
    db.setdefault(k,{'ep':{}}).update(name=t,current=c)
with ThreadPoolExecutor(4) as pool:list(pool.map(scan,found))
print('episodes',sum(len(v['ep']) for v in db.values()))
file.write_text(json.dumps(db,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')