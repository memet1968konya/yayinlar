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
def numberone(rows):
    primary = [
        ('NR1 Aşk TV', 'https://b01c02nl.mediatriple.net/videoonlylive/mtkgeuihrlfwlive/u_stream_5c9e18f9cea15_1/playlist.m3u8'),
        ('NR1 Damar TV', 'https://b01c02nl.mediatriple.net/videoonlylive/mtkgeuihrlfwlive/u_stream_5c9e198784bdc_1/playlist.m3u8'),
        ('NR1 Dance TV', 'https://b01c02nl.mediatriple.net/videoonlylive/mtkgeuihrlfwlive/u_stream_5c9e2aa8acf44_1/playlist.m3u8'),
        ('NR1 TV HD', 'https://b01c02nl.mediatriple.net/videoonlylive/mtkgeuihrlfwlive/u_stream_5c9e17cd6360b_1/playlist.m3u8'),
        ('Fashion One TV', 'https://b01c02nl.mediatriple.net/videoonlylive/mtkgeuihrlfwlive/u_stream_5c9e2ee6997cb_1/playlist.m3u8'),
        ('NR1 Türk TV', 'https://number1.radyotvonline.net/hls/play/number1_turk_tv.m3u8'),
    ]
    for name,link in primary:
        yield name,'Number One',link
    for name,group,link in rows:
        if re.fullmatch(r'(?:number ?(?:1|one)|nr1)(?: (?:ask|aşk|damar|dance|tv|fashion one|türk|hd))?(?: \(720p\))?',name or '',re.I):
            continue
        yield name,group,link
from gledai import collect
seed=base/'gledai-kaynak.m3u'
old=out/'tv.m3u'
bg,direct_count=collect(get,parse,seed.read_text() if seed.exists() else '',
                        backup=True,previous=old.read_text() if old.exists() else '')
report['gledai_direct']=direct_count
report['gledai_total']=len(bg)
live=playlist(numberone(tv+bg))
from karakuyu import PREFIX, update
if old.exists():
    previous = old.read_text().splitlines()
    live = update(live, {line:previous[i+1] for i,line in enumerate(previous) if line.startswith(PREFIX)})
count=live.count('#EXTINF:')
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
    if local or not titles:continue
    statefile=out/(kind+'-tarama.json')
    state=json.loads(statefile.read_text()) if statefile.exists() else {'next':0,'items':{},'episodes':{}}
    items=list(titles.values())
    start=time.monotonic()
    errors=0
    for _ in range(min(60,len(items))):
        if time.monotonic()-start>310 or errors>=3:break
        i=state['next']%len(items)
        x=items[i]
        key=x['id']
        params={'title':x['ad']}
        tag=''
        try:
            if kind=='dizi':
                if key not in state['episodes']:
                    meta=json.loads(get('https://v3-cinemeta.strem.io/meta/series/'+key+'.json'))['meta']
                    eps=sorted({(v['season'],v['episode']) for v in meta.get('videos',[]) if isinstance(v.get('season'),int) and isinstance(v.get('episode'),int) and v['season']>0 and v['episode']>0})
                    if not eps:
                        state['next']=i+1
                        continue
                    state['episodes'][key]={'list':eps,'pos':0}
                ep=state['episodes'][key]
                a,b=ep['list'][ep['pos']%len(ep['list'])]
                params.update(season=a,episode=b)
                tag=f' S{a:02d}E{b:02d}'
            elif key.startswith('tmdb:'):
                params.update(type='movie',tmdbId=key[5:],year=x['yil'])
            else:params.update(type='movie')
            res=json.loads(get('https://api.cinetrack.site/api/catalog/sources?'+url.urlencode(params)))
            rows=res.get('sources') or []
            if not rows and key.startswith('tmdb:'):
                time.sleep(1)
                rows=json.loads(get('https://api.cinetrack.site/api/nuvio/stream?type=movie&tmdbId='+key[5:])).get('sources') or []
            vids=[]
            for row in rows:
                u=row.get('url')
                if allowed(u) and not url.urlparse(u).query and re.search(r'\.(?:mp4|m3u8|mkv)$',u,re.I):
                    vids.append([x['ad']+tag,clean(row.get('sourceName') or kind),u])
            state['items'][key+tag]=vids
            if tag:ep['pos']+=1
            errors=0
        except Exception as e:
            code=getattr(e,'code',0)
            report[kind+'_hata']=code or type(e).__name__
            if code in (401,403,429):break
            errors+=1
        finally:time.sleep(1)
        state['next']=i+1
    write(statefile.name,state)
    videos=playlist(row for group in state['items'].values() for row in group)
    if '#EXTINF:' in videos or (out/(kind+'.m3u')).exists():write(kind+'.m3u',videos)
    report[kind+'_video']=videos.count('#EXTINF:')
write('durum.json',report)
print(report)
