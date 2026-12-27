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
exclude={'bize-ulasin','gizlilik-bildirimi','haberler','kunye','rss-bilgi','site-haritasi','uydu-frekanslari','veri-politikasi'}
for k in exclude: db.pop(k,None)
def pretty(t):
    if t=='A.B.İ.':return t
    return ' '.join(x[0]+x[1:].translate(str.maketrans('Iİ','ıi')).lower() for x in t.split())
def names():
    for path in ['/eski-diziler','/diziler']:
        doc=get(path)
        doc=re.split(r'<main\b',doc,flags=re.I)[-1].split('</main>')[0]
        for k,t,b in links(doc):
            if not re.fullmatch('[a-z0-9-]+',k) or k in ('diziler','eski-diziler','programlar','canli-yayin','yayin-akisi','atv-haber','dizi-tv'):continue
            if not t or k in exclude:continue
            if path=='/diziler' and not t.startswith('İZLE '):continue
            if path=='/eski-diziler' and (not t.isupper() or t.startswith('İZLE ') or t in ('HAKKINDA','TÜMÜ','CANLI TV İZLE')):continue
            t=re.sub(r'^İZLE\s+','',t)
            t=re.sub(r'\s+\S+ - \d\d:\d\d.*','',t)
            yield k,pretty(t),path=='/diziler'
def scan(k):
    time.sleep(.28)
    try:
        doc=get('/'+k+'/bolumler')
        options=re.findall(r"""<option\b[^>]*value=["']([^"']+)["'][^>]*>([^<]*)""",doc,re.I)
        if k=='kardes-payi':print('example',options[:3],[(u,t[:50]) for u,t,_ in links(doc) if u.startswith(k)][:10])
        for url,t in options:
            u=urlsplit(url).path.strip('/')
            m=re.match(r'^\s*(\d+)\s*\.?\s*Bölüm',t,re.I)
            if m and u.startswith(k+'/') and re.fullmatch(r'[-a-z0-9_/]+/izle',u) and not re.search('fragman|ozet|sahne|klip',u):
                db[k]['ep'][str(int(m[1]))]=u
        for u,t,b in links(doc):
            if not u.startswith(k+'/') or not u.endswith('/izle'):continue
            n=re.search(r'/(?:[\w-]*?-)?(\d+)-bolum(?:-[\w-]+)?/izle$',u)
            if n and not re.search('fragman|ozet|sahne|klip',u):db[k]['ep'][str(int(n[1]))]=u
        db[k]['checked']=bool(db[k]['ep'])
    except Exception as e: print('Skipped',k,type(e).__name__)
found={k:(t,c) for k,t,c in names()}
print('names',len(found),list(found)[:10],list(found)[-12:])
if len(found)<100:raise ValueError('Missing archive')
for k,(t,c) in found.items():
    db.setdefault(k,{'ep':{}}).update(name=t,current=c)
slot=int(time.time()//1800)%48
jobs=[k for i,k in enumerate(found) if found[k][1] or not db[k].get('checked') or i%48==slot]
with ThreadPoolExecutor(5) as pool:list(pool.map(scan,jobs))
print('episodes',sum(len(v['ep']) for v in db.values()))
file.write_text(json.dumps(db,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')