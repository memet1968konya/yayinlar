import re,html,json,time,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).parent/'liste'
DB=ROOT/'showtv.json'
data=json.loads(DB.read_text()) if DB.exists() else {}
def get(path):
    time.sleep(.2)
    return subprocess.check_output(['curl','-fsSL','--max-time','20','--retry','1','-H','X-Requested-With: XMLHttpRequest','-H','Accept: application/json' if '?' in path else 'Accept: text/html','https://www.showtv.com.tr'+path]).decode()
def cards(s):
    for k,i,t in re.findall(r'href="/dizi/tanitim/([a-z0-9-]+)/(\d+)"\s+title="([^"]+)"',s):
        if t!='Detaylar':yield k,i,html.unescape(t).strip()
def catalogue():
    new=get('/diziler')
    old=get('/diziler/arsivdeki-diziler')
    names={k:(i,t) for k,i,t in cards(new.split('id="seriesGrid"')[-1]+old.split('id="seriesGrid"')[-1])}
    cur=set(re.findall('href="/dizi/tanitim/([a-z0-9-]+)/',new.split('id="seriesGrid"')[0]))
    for page in range(2,70):
        part=json.loads(get('/diziler/arsivdeki-diziler/daha-fazla?page='+str(page)))
        names.update({k:(i,t) for k,i,t in cards(part['html'])})
        if not part['hasMore']:break
    print('catalogue',len(names),cur,flush=True)
    if len(names)<20:raise ValueError('incomplete')
    for k,(i,t) in names.items():
        data.setdefault(k,{'ep':{}}).update(name=t,current=k in cur,id=i)
def scan(k):
    x=data[k]
    try:
        for page in range(1,80):
            part=json.loads(get('/video/sezon/'+x['id']+'?base=series&section=episodes&limit=50&page='+str(page)))
            for path in re.findall('href="/dizi/tum_bolumler/([a-z0-9-]+/[0-9]+)"',part['html']):
                m=re.search(r'-sezon-(\d+)-bolum-(\d+)-izle/',path)
                if not m:print('other',k,path,flush=True);continue
                season,n=map(int,m.groups())
                if season>0 and n>0:x['ep'][f'{season}-{n}']=path
            if not part['hasMore']:break
        x['ok']=bool(x['ep'])
    except Exception as e:print('retry',k,type(e).__name__,flush=True)
    print(k,len(x['ep']),flush=True)
if __name__=='__main__':
    catalogue()
    slot=int(time.time()//1800)%48
    jobs=[k for i,k in enumerate(sorted(data)) if data[k]['current'] or not data[k].get('ok') or i%48==slot]
    with ThreadPoolExecutor(5) as pool:list(pool.map(scan,jobs))
    count=sum(len(x['ep']) for x in data.values())
    if not count:raise ValueError('No episodes')
    print('TOTAL',len(data),count)
    DB.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
