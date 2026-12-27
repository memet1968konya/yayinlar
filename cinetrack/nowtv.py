"""Public NOW / FOX series and episode catalogue. No video files are stored."""
import json,re,time,os
from pathlib import Path
from urllib.parse import urlsplit,unquote
from playwright.sync_api import sync_playwright
base="https://www.nowtv.com.tr"
out=Path(__file__).parent/"liste/nowtv.json"
out.parent.mkdir(exist_ok=True)
db=json.loads(out.read_text()) if out.exists() else {}
shows={}
def paths(page):
    return page.locator("a[href]").evaluate_all("""as=>as.filter(a=>a.hostname===location.hostname).map(a=>[a.pathname,(a.getAttribute('title')||a.querySelector('img')?.alt||a.innerText||'').trim().split('\\n')[0]])""")
def visit(p,path):
    r=p.goto(base+path,wait_until="domcontentloaded",timeout=30000)
    p.wait_for_timeout(650)
    if not r or not r.ok:raise ValueError(r.status if r else 'no response')
def more(p):
    for _ in range(150):
        b=p.get_by_text(re.compile(r'^\s*Daha\s+Fazla(?:\s+Göster)?\s*$',re.I))
        btn=next((x for x in b.all() if x.is_visible()),None)
        if not btn:break
        n=p.locator('a[href]').count()
        btn.evaluate('el=>el.click()')
        try:p.wait_for_function("n=>document.querySelectorAll('a[href]').length>n",arg=n,timeout=4000)
        except Exception:break
        p.wait_for_timeout(350)
def discover(p):
    for path in ['/dizi-arsivi','/diziler']:
        try:
            visit(p,path)
            print(path,p.title()[:85],flush=True)
            more(p)
            for url,title in paths(p):
                m=re.fullmatch(r'/([A-Za-z0-9_-]+)/(izle|bolumler)/?',url)
                if m:shows[m[1]]=title[:80]
            print('series candidates',len(shows),list(shows)[:8],flush=True)
        except Exception as e:print(path,str(e)[:110])
    for key in db:shows.setdefault(key,db[key]['name'])
def scan(p,key):
    visit(p,'/'+key+'/bolumler')
    title=p.title()
    if 'program' in title.lower():return
    name=re.split(r'\s+(?:Dizisi|Dizi|[-|])\s*',title,flags=re.I)[0].strip()
    if not name or len(name)>85 or name.upper()=='NOW':name=key.replace('-',' ')
    item=db.get(key,dict(name=name,ep={}))
    found={}
    def collect(season):
        for url,t in paths(p):
            match=re.fullmatch('/'+re.escape(key)+r'/bolum/(\d+)/?',url,re.I)
            if match:
                num=str(int(match[1]))
                if num not in found or season:found[num]=season or item['ep'].get(num,1)
    more(p)
    collect(None)
    opts=p.locator('select').evaluate_all("""els=>els.map(e=>Array.from(e.options,o=>o.text.trim()))""")
    if key in ['Yasak-Elma','Kiskanmak'] or not db:print(key,title[:90],str(opts)[:230],len(found),flush=True)
    for i,labels in enumerate(opts):
        choices=[(j,re.search(r'(\d+)\s*\.?\s*sezon',x,re.I)) for j,x in enumerate(labels)]
        choices=[(j,int(m[1])) for j,m in choices if m]
        if len(choices)<2:continue
        for j,s in choices:
            try:
                p.locator('select').nth(i).select_option(index=j,force=True,timeout=3000)
                p.wait_for_timeout(1100)
                more(p)
                collect(s)
            except Exception:pass
        break
    if found:
        item['ep'].update(found)
        # A persistent previous-episode link appears outside the season selector.
        high=1
        for num in sorted(item['ep'],key=int):
            high=max(high,item['ep'][num])
            item['ep'][num]=high
        item['name']=name
        db[key]=item
        print(key,len(item['ep']),flush=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    ctx=browser.new_context(locale='tr-TR')
    ctx.route('**/*',lambda r:r.abort() if r.request.resource_type in ['image','media','font'] or not (urlsplit(r.request.url).hostname or '').endswith(('nowtv.com.tr','merlincdn.net','fox.com.tr')) else r.continue_())
    page=ctx.new_page()
    discover(page)
    for key in sorted(shows,key=lambda k:k in db):
        try:scan(page,key)
        except Exception as e:print(key,str(e)[:90],flush=True)
    browser.close()
if not db:raise SystemExit('No episodes detected')
out.write_text(json.dumps(db,ensure_ascii=False,sort_keys=True,indent=1)+'\n')
print('TOTAL',len(db),sum(len(d['ep']) for d in db.values()))
