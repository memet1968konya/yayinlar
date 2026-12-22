import os,json,re,time,urllib.request as http,urllib.parse as url
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

base=Path(__file__).resolve().parent
cfg=json.loads((base/'kaynak.json').read_text())
out=base/'liste'
out.mkdir(exist_ok=True)
local=os.getenv('CT_FIXTURES')
report={}
def write(name,data):
    if not isinstance(data,str): data=json.dumps(data,ensure_ascii=False,indent=1)+'\n'
    (out/name).write_text(data)
def get(uri):
    if local: raise OSError()
    with http.urlopen(http.Request(uri,headers={'User-Agent':'CineTrack-List/1.0','Accept-Encoding':'identity'}),timeout=10) as r:
        return r.read(12000000).decode('utf-8-sig','replace')
def clean(s):
    return ' '.join(str(s or '').replace('"',"'").split())[:190]
def allowed(u):
    if not isinstance(u,str) or re.search(r'[\s|#@\\]|(?:token|secret|signature|authkey|password|/live/[^/]+/[^/]+/\d+)',u,re.I):return False
    try:
        p=url.urlsplit(u)
        return p.scheme in ('http','https') and bool(p.hostname) and all(k.lower() in ('app','ce','platform','x','id','channel','quality') for k,v in url.parse_qsl(p.query,keep_blank_values=True))
    except ValueError:return False
def parse(body):
    info=None
    for line in body.splitlines():
        line=line.strip()
        if line.startswith('#EXTINF'):
            attr=dict(re.findall(r'([\w-]+)="([^"]*)"',line))
            title=re.sub(r'"[^"]*"','',line).partition(',')[2]
            info=(title or attr.get('tvg-name'),attr.get('group-title','TV'),attr)
        elif info and line.startswith(('https://','http://')):
            title,group,attr=info
            yield title,group,line
            for key,link in attr.items():
                if key.lower().startswith('yedek'):yield title,group,link
            info=None
def remote(item):
    key,uri=item
    try:
        raw=(Path(local)/(key+'.m3u')).read_text() if local else get(uri)
        if key=='vavo':
            items=json.loads(raw)['channels']
            rows=[(x.get('name') or x.get('title'),x.get('group') or x.get('category'),x.get('url') or x.get('stream_url') or x.get('stream')) for x in items]
        else: rows=list(parse(raw))
        return key,rows
    except Exception as e:return key,[]
def playlist(rows):
    seen=set()
    lines=['#EXTM3U']
    for name,group,u in rows:
        if not name or not allowed(u) or u in seen:continue
        seen.add(u)
        lines.extend([f'#EXTINF:-1 group-title="{clean(group) or "TV"}",{clean(name)}',u])
    return '\n'.join(lines)+'\n'
def fixed(x):
    u=x['url']
    if u.endswith('.txt'):
        try:
            u=next(t.strip() for t in get(u).splitlines() if t.strip().startswith(('https://','http://')))
        except Exception:return None
    return (x['name'],x['group'],u)
with ThreadPoolExecutor(6) as pool:
    tv=[row for row in pool.map(fixed,cfg['channels']) if row]
    report['apk']=len(tv)
    for k,rows in pool.map(remote,cfg['feeds'].items()):
        report[k]=len(rows)
        tv.extend(rows)
live=playlist(tv)
count=live.count('#EXTINF:')
old=out/'tv.m3u'
if not old.exists() or count>=old.read_text().count('#EXTINF:')*.8: write('tv.m3u',live)
else: report['tv_uyari']='Kaynak kaybı, eski liste korundu'
report['tv_kayit']=old.read_text().count('#EXTINF:')
for kind,typ in [('film','movie'),('dizi','series')]:
    titles={}
    catalog=out/(kind+'.json')
    if catalog.exists(): titles={x['id']:x for x in json.loads(catalog.read_text())}
    for skip in range(0,2000,100):
        try:
            suffix=f'/skip={skip}' if skip else ''
            rows=json.loads(get(f'https://v3-cinemeta.strem.io/catalog/{typ}/top{suffix}.json'))['metas']
            before=len(titles)
            for x in rows:
                if re.fullmatch('tt[0-9]+',x.get('id','')):
                    titles[x['id']]={'id':x['id'],'ad':clean(x.get('name')),'yil':clean(x.get('releaseInfo'))}
            if not rows or len(rows)<100:break
            time.sleep(.5)
        except Exception:break
    if titles:write(catalog.name,list(titles.values()))
    report[kind+'_katalog']=len(titles)
    sources=[x['name'] for x in cfg['providers'] if x[kind]]
    write(kind+'-kaynaklar.json',sources)
    report[kind+'_saglayici']=len(sources)
    videos=[]
    # Only use a title and episode supplied by the catalog. No account data.
    for x in list(titles.values())[:20]:
        if local:break
        params={'title':x['ad']}
        if kind=='dizi':params.update(season=1,episode=1)
        try:
            res=json.loads(get('https://api.cinetrack.site/api/catalog/sources?'+url.urlencode(params)))
            for row in res.get('sources',[]):
                u=row.get('url')
                if allowed(u) and not url.urlparse(u).query and re.search(r'\.(?:mp4|m3u8|mkv)$',u,re.I):
                    videos.append((x['ad']+(' S01E01' if kind=='dizi' else ''),row.get('sourceName') or kind,u))
        except Exception as e:
            if getattr(e,'code',0) in (401,403,429):break
        time.sleep(1)
    if videos:write(kind+'.m3u',playlist(videos))
    report[kind+'_yeni_video']=len(videos)
write('durum.json',report)
print(report)
