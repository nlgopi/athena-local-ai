"""Website bug check -> one HTML file (2026-12-17).  Usage: bugs.py URL page|site   (prints progress and a result as JSON)
Looks at pages the way a visitor does, in a hidden throw-away Chrome behind gate.py. It only reads: no forms are sent and
nothing is pressed. At most 12 pages, about one a second. Every finding is something measured, not a guess by a model."""
import asyncio as aio,base64,html,json,os,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit,urldefrag
from playwright.async_api import async_playwright
from gate import Gate,ADS
EXPORTS=Path(__file__).resolve().parent/'exports'
host=lambda u:(urlsplit(u).hostname or '').removeprefix('www.')
ad=lambda h:any(h==a or h.endswith('.'+a) for a in ADS)
LOOK=r"""()=>{const out=[],vis=e=>e.checkVisibility({visibilityProperty:true,opacityProperty:true}),txt=e=>(e.innerText||e.getAttribute('aria-label')||'').trim().replace(/\s+/g,' ').slice(0,80),
 add=(kind,level,what,e,fix)=>{let box=null;if(e){const r=e.getBoundingClientRect();if(r.width>2&&r.height>2)box=[r.x+scrollX,r.y+scrollY,r.width,r.height]}out.push({kind,level,what,fix,box,html:e?e.outerHTML.replace(/\s+/g,' ').slice(0,220):''})};
 for(const i of document.images){const s=i.currentSrc||i.src;if(i.complete&&i.naturalWidth===0&&s&&!s.startsWith('data:')&&vis(i))add('Broken image','high','An image doesn’t load: '+s.split('/').pop().split('?')[0].slice(0,80),i,'Upload the image again or correct its address.');
  else if(!i.hasAttribute('alt')&&vis(i)&&i.getBoundingClientRect().width>40)add('Image without description','low','Image has no alt text: '+s.split('/').pop().split('?')[0].slice(0,80),i,'Add alt text, or alt="" if it is only decoration.')}
 if(!document.title.trim())add('Missing page title','medium','The page has no title.',null,'Add a <title>.');
 if(!document.querySelector('meta[name=description]')?.content?.trim())add('Missing description','low','No meta description for search engines.',null,'Add a short meta description.');
 if(!document.documentElement.lang)add('Language not set','low','The page doesn’t say which language it is in.',null,'Add lang="en" to <html>.');
 if(!document.querySelector('meta[name=viewport]'))add('Not set up for phones','medium','No viewport setting, so phones show a tiny desktop page.',null,'Add <meta name="viewport" content="width=device-width">.');
 const h1=[...document.querySelectorAll('h1')].filter(vis);if(!h1.length)add('No main heading','low','The page has no visible H1 heading.',null,'Give the page one H1.');
 for(const e of document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=image]),select,textarea'))if(vis(e)&&!e.labels?.length&&!e.getAttribute('aria-label')&&!e.getAttribute('aria-labelledby')&&!e.title&&!e.placeholder)add('Form field without a label','medium','A '+(e.type||e.tagName.toLowerCase())+' field has no label.',e,'Add a <label> for it.');
 for(const e of document.querySelectorAll('a,button,[role=button]'))if(vis(e)&&!txt(e)&&!e.title&&!e.querySelector('img[alt]:not([alt=""]),svg title,[aria-label]')&&!e.getAttribute('aria-labelledby')&&e.getBoundingClientRect().width>8)add('Button or link without a name','medium','Visitors using a screen reader hear nothing for this control.',e,'Add text or an aria-label.');
 for(const e of document.querySelectorAll('a'))if(vis(e)&&txt(e)){const h=e.getAttribute('href');if(h===''||h==='#'&&!e.onclick&&!e.getAttribute('role')&&!e.dataset.toggle&&!e.dataset.bsToggle&&!e.getAttribute('aria-haspopup')&&!e.closest('li')?.querySelector('ul')&&!/sub-?menu|dropdown|caret/i.test(e.outerHTML)&&!e.closest('[class*=has-children],[class*=submenu],[class*=dropdown]'))add('Link that goes nowhere','medium','“'+txt(e)+'” has no destination.',e,'Point it at a page or remove it.');else if(/^https?:\/\/(localhost|127\.|192\.168\.)/.test(h||''))add('Link to a private address','high','“'+txt(e)+'” points to '+h,e,'Use the public address.')}
 const body=document.body.innerText,lorem=body.match(/lorem ipsum[^\n]{0,50}/i);if(lorem)add('Placeholder text','high','Left-over filler: “'+lorem[0]+'”',[...document.querySelectorAll('p,h1,h2,h3,h4,li,span,div')].filter(e=>/lorem ipsum/i.test(e.innerText||'')).pop(),'Replace it with real text.');
 const raw=body.match(/(\{\{[^}\n]{1,40}\}\}|\[object Object\]|\bundefined undefined\b|\bNaN\b|&amp;|&nbsp;|%%\w+%%)/);if(raw)add('Code showing in the page','high','Visitors see “'+raw[0]+'”.',null,'Fix the template that prints it.');
 const year=body.match(/(?:©|copyright)\s*(?:\w+\s){0,3}(20\d\d)(?!\s*[-–])/i);if(year&&+year[1]<new Date().getFullYear()-1)add('Out-of-date year','low','The footer says '+year[0].trim()+'.',null,'Update the year.');
 return {items:out.slice(0,120),links:[...new Set([...document.querySelectorAll('a[href]')].filter(a=>/^https?:/.test(a.href)).map(a=>a.href.split('#')[0]))].slice(0,150),names:Object.fromEntries([...document.querySelectorAll('a[href]')].map(a=>[a.href.split('#')[0],txt(a)]).filter(x=>x[1]).slice(0,300))}}"""
WIDE=r"""()=>{const w=innerWidth,d=document.documentElement;if(Math.max(d.scrollWidth,document.body.scrollWidth)<=w+6||/hidden|clip/.test(getComputedStyle(d).overflowX+getComputedStyle(document.body).overflowX))return null;
 const e=[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.right>w+6&&r.width>30&&e.checkVisibility()}).sort((a,b)=>b.getBoundingClientRect().right-a.getBoundingClientRect().right)[0];return {by:Math.round(Math.max(d.scrollWidth,document.body.scrollWidth)-w),html:e?e.outerHTML.replace(/\s+/g,' ').slice(0,200):''}}"""
WALL=re.compile(r"(?i)just a moment|attention required|access denied|are you (?:a )?(?:human|robot)|captcha|request blocked|security check")
ORDER=dict(high=0,medium=1,low=2)
def out(**k):print(json.dumps(k),flush=True)
async def settle(p):
    last=-1
    for _ in range(14):
        n=await p.evaluate("()=>document.images.length*7+(document.body?.innerText.length||0)+[...document.images].filter(i=>i.complete).length")
        if n==last:break
        last=n;await aio.sleep(.3)
async def look(ctx,url,seen):
    """One page: desktop view, a scroll so lazy pictures load, then a phone-sized view."""
    p=await ctx.new_page();found=[];errs=[];bad=[]
    p.on('pageerror',lambda e:errs.append(str(e).split('\n')[0][:200]))
    p.on('dialog',lambda d:aio.create_task(d.dismiss()))
    p.on('response',lambda r:bad.append((r.status,r.url,r.request.resource_type)) if r.status>=400 and r.request.resource_type!='document' and not ad(host(r.url)) else None)
    t0=time.monotonic()
    try:
        try:r=await p.goto(url,wait_until='domcontentloaded',timeout=20000)
        except Exception as e:return dict(url=url,title='',status=0,found=[dict(kind='Page didn’t open',level='high',what='It didn’t load ('+str(e).split('\n')[0][-70:]+').',fix='Check the address and the server.',box=None,html='')],links=[],names={},shot='')
        took=time.monotonic()-t0;title=await p.title()
        if WALL.search(title) or r and r.status in (401,403,429):return dict(url=url,title=title,status=r.status if r else 0,blocked=True,found=[],links=[],names={},shot='')
        if r and r.status>=400:return dict(url=url,title=title,status=r.status,found=[dict(kind='Page error',level='high',what=f'The page answers with error {r.status}.',fix='Restore the page or redirect it.',box=None,html='')],links=[],names={},shot='')
        await settle(p);await p.evaluate("async()=>{for(let y=0;y<Math.min(document.body.scrollHeight,12000);y+=700){scrollTo(0,y);await new Promise(r=>setTimeout(r,70))}scrollTo(0,0)}");await aio.sleep(.5)
        d=await p.evaluate(LOOK);found=d['items']
        if took>6:found.append(dict(kind='Slow page',level='medium',what=f'It took {took:.0f} seconds before anything could show.',fix='Check hosting, large files and slow scripts.',box=None,html=''))
        for e in dict.fromkeys(errs):
            if not re.search(r'(?i)gtag|dataLayer|fbq|google_tag|adsbygoogle|_hsq|clarity',e):found.append(dict(kind='Script error',level='medium',what=e,fix='Open the browser console on this page to find the script.',box=None,html=''))
        for st,u,kind in list(dict.fromkeys(bad))[:12]:
            if kind=='image' or host(u)==host(url):found.append(dict(kind='Missing file',level='medium',what=f'A {kind} file answers with error {st}: {u[:140]}',fix='Upload the file or remove the reference.',box=None,html=''))
        img='';tall=min(await p.evaluate('document.documentElement.scrollHeight'),6000);marks=[f for f in found if f['box'] and f['level']!='low' and f['box'][1]<tall]
        for n,f in enumerate(marks,1):f['mark']=n
        if marks:await p.evaluate("ms=>{for(const [n,b] of ms){const d=document.createElement('div');d.style.cssText=`position:absolute;z-index:2147483647;pointer-events:none;left:${b[0]-3}px;top:${b[1]-3}px;width:${b[2]}px;height:${b[3]}px;border:3px solid #e0352b;border-radius:4px`;const t=document.createElement('b');t.textContent=n;t.style.cssText='position:absolute;left:-3px;top:-24px;background:#e0352b;color:#fff;font:700 14px system-ui;padding:2px 7px;border-radius:4px';d.append(t);document.body.append(d)}}",[[f['mark'],f['box']] for f in marks])
        try:img=base64.b64encode(await p.screenshot(type='jpeg',quality=55,full_page=tall>820,clip=dict(x=0,y=0,width=1280,height=max(tall,820)) if tall>820 else None,timeout=9000)).decode()
        except Exception:pass
        await p.set_viewport_size(dict(width=390,height=844));await aio.sleep(.6);w=await p.evaluate(WIDE)
        if w:found.append(dict(kind='Too wide for a phone',level='high' if w['by']>60 else 'medium',what=f'At phone width the page is {w["by"]} pixels too wide, so visitors must scroll sideways.',fix='Find the element that sticks out and let it shrink.',box=None,html=w['html']))
        return dict(url=p.url,title=title,status=r.status if r else 200,found=found,links=d['links'],names=d['names'],shot=img)
    finally:await p.close()
async def check(ctx,links,first):
    """Ask each address whether it answers: same site politely, one a second; other sites once each, a few at a time."""
    dead={};start=host(first);mine=[u for u in links if host(u)==start][:60];rest=[u for u in links if host(u)!=start and not re.search(r'(?i)linkedin|facebook|instagram|twitter|//x\.com|tiktok|whatsapp|wa\.me|google\.',host(u)+' //'+host(u))][:40]
    async def one(u):
        try:
            r=await ctx.request.get(u,timeout=12000,max_redirects=6);s=r.status;await r.dispose()
            if s in (404,410) or s>=500:dead[u]=f'answers with error {s}'
        except Exception as e:
            s=str(e)
            if re.search(r'(?i)ENOTFOUND|getaddrinfo|ERR_NAME|certificate|CERT_',s):dead[u]='has no working address' if not re.search('(?i)cert',s) else 'has a security certificate problem'
    async def own():
        for u in mine:
            if not re.search(r'(?i)logout|signout|delete|remove|unsubscribe|add-to-cart|\.(?:zip|exe|dmg|mp4|pdf)(?:$|\?)',u):await aio.gather(one(u),aio.sleep(.6))
    async def others():
        g=aio.Semaphore(4)
        async def lim(u):
            async with g:await one(u)
        await aio.gather(*map(lim,rest))
    await aio.gather(own(),others());return dead,len(mine)+len(rest)
def page(pages,dead,checked,url,notes,took):
    e=html.escape;total=[f for p in pages for f in p['found']];n=lambda l:sum(f['level']==l for f in total)
    css="body{font:16px/1.55 system-ui;margin:0;color:#16323d;background:#f3f7f9}main{max-width:1020px;margin:auto;padding:34px 22px}h1{font-size:27px;margin:0 0 4px}h2{font-size:19px;margin:0 0 2px;overflow-wrap:anywhere}small,.m{color:#567}section{background:#fff;border:1px solid #d3dee4;border-radius:12px;padding:18px 20px;margin:18px 0}.n{display:flex;gap:12px;margin:18px 0}.n div{background:#fff;border:1px solid #d3dee4;border-radius:12px;padding:12px 18px;min-width:90px}.n b{display:block;font-size:26px}.b{border-top:1px solid #e3eaee;padding:12px 0}.t{display:inline-block;font-size:12px;font-weight:700;padding:2px 8px;border-radius:20px;margin-right:8px}.high{background:#fbdcd9;color:#8d1c14}.medium{background:#fdeccb;color:#7a4b00}.low{background:#e2ecf1;color:#33505e}code{display:block;background:#f0f4f6;border-radius:6px;padding:7px 9px;margin-top:6px;font-size:12.5px;overflow-wrap:anywhere}img{max-width:100%;border:1px solid #d3dee4;border-radius:8px;margin-top:10px}summary{cursor:pointer;color:#12537b;margin-top:10px}.k{background:#e0352b;color:#fff;border-radius:4px;padding:1px 6px;font-weight:700;margin-right:6px}"
    h=f'<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Bug report · {e(host(url))}</title><style>{css}</style><main><h1>Bug report for {e(host(url))}</h1><div class=m>{time.strftime("%d %B %Y, %H:%M")} · '+(f'{len(pages)} page{"s" if len(pages)!=1 else ""} opened · {checked} links tested · {took:.0f} seconds' if pages else f'{len(notes)} noted by hand')+'</div><div class=n>'+''.join(f'<div><b>{n(l)}</b>{w}</div>' for l,w in (('high','Serious'),('medium','Should fix'),('low','Minor')) if pages)+'</div>'
    if notes:
        h+='<section><h2>Problems you noticed</h2>'+''.join(f'<div class=b><strong>{e(x["what"])}</strong><br><small>{e(x["title"])} · {e(x["url"])} · {e(x["at"])}</small>'+(f'<br><img alt="Screenshot of the page" src="data:image/jpeg;base64,{x["shot"]}">' if x.get('shot') else '')+'</div>' for x in notes)+'</section>'
    for p in sorted(pages,key=lambda p:min([ORDER[f['level']] for f in p['found']] or [9])):
        h+=f'<section><h2>{e(p["title"] or p["url"])}</h2><small>{e(p["url"])}</small>'
        if p.get('blocked'):h+='<div class=b>This page refuses automated visitors, so it wasn’t checked.</div>'
        elif not p['found']:h+='<div class=b>No problems found by these tests.</div>'
        group={}
        for f in p['found']:group.setdefault((ORDER[f['level']],f['kind']),[]).append(f)
        for (_,kind),fs in sorted(group.items()):
            h+=f'<div class=b><span class="t {fs[0]["level"]}">{dict(high="Serious",medium="Should fix",low="Minor")[fs[0]["level"]]}</span><strong>{e(kind)}{" · "+str(len(fs)) if len(fs)>1 else ""}</strong>'
            for f in fs[:8]:h+='<div>'+(f'<span class=k>{f["mark"]}</span>' if f.get('mark') else '')+e(f['what'])+'</div>'+(f'<code>{e(f["html"])}</code>' if f['html'] and len(fs)<4 else '')
            if len(fs)>8:h+=f'<div class=m>and {len(fs)-8} more like this</div>'
            h+=f'<div class=m>How to fix: {e(fs[0]["fix"])}</div></div>'
        if p['shot']:h+=f'<details><summary>See the page{", with numbered problems marked" if any(f.get("mark") for f in p["found"]) else ""}</summary><img alt="Screenshot of the page" src="data:image/jpeg;base64,{p["shot"]}"></details>'
        h+='</section>'
    return h+('' if pages else '</main></html>') if not pages else h+'<p class=m>Tested automatically: page errors, broken links and images, script errors, missing files, phone layout, labels and page basics. Buttons and forms were not pressed. Ads and trackers were switched off during the test.</p></main></html>'
async def main(url,scope):
    t0=time.monotonic();first=url;cap=12 if scope=='site' else 1
    async with async_playwright() as pw:
        g=await Gate().start();proxy={'server':f'http://127.0.0.1:{g.port}','bypass':'<-loopback>'}
        b=await pw.chromium.launch(channel='chrome',headless=True,chromium_sandbox=True,proxy=proxy,args=['--disable-sync','--disable-background-networking','--disable-extensions','--disable-quic','--mute-audio'])
        ctx=await b.new_context(viewport=dict(width=1280,height=820),accept_downloads=False,service_workers='block',permissions=[])
        todo=[url];seen=set();pages=[];links={};names={}
        key=lambda u:re.sub(r'/(?:index\.\w+)?$','',urldefrag(u)[0].split('?')[0].lower().replace('://www.','://'))
        while todo and len(pages)<cap:
            u=todo.pop(0)
            if key(u) in seen:continue
            seen.add(key(u));t=time.monotonic();p=await look(ctx,u,seen)
            if pages and host(p['url'])!=host(first):continue
            seen.add(key(p['url']));pages.append(p);out(progress=len(pages),page=p['title'])
            if len(pages)==1:first=p['url']
            for l in p['links']:links.setdefault(l,p);names.setdefault(l,p['names'].get(l,''))
            if cap>1:todo+=[l for l in p['links'] if host(l)==host(first) and key(l) not in seen and not re.search(r'(?i)\.(?:pdf|jpe?g|png|webp|zip|docx?|xlsx?|mp4)$|/(?:wp-admin|login|logout|cart|checkout|account|tag|author|feed)\b|[?&]add-to-cart',l)]
            await aio.sleep(max(0,1-(time.monotonic()-t)))
        done={p['url'].split('#')[0] for p in pages}
        dead,n=await check(ctx,[l for l in links if l not in done],first)
        for l,why in dead.items():links[l]['found'].append(dict(kind='Broken link',level='high',what=(f'“{names[l]}” ' if names.get(l) else 'A link ')+f'leads to {l[:140]}, which {why}.',fix='Correct or remove the link.',box=None,html=''))
        await b.close()
    if all(p.get('blocked') for p in pages):out(done=True,blocked=True,file='',n=0);return
    once=set()          # the same header or footer problem on every page is reported once
    for p in pages:
        keep=[]
        for f in p['found']:
            k=(f['kind'],f['what'],f['html']) if f['kind'] in ('Image without description','Link that goes nowhere','Button or link without a name','Form field without a label','Missing file','Out-of-date year','Script error','Language not set','Broken image') else None
            if k and k in once:continue
            if k:once.add(k)
            keep.append(f)
        p['found']=keep
    notes=[]
    try:notes=[x for x in json.loads((EXPORTS/'bug-notes.json').read_text()) if host(x['url'])==host(first)]
    except (OSError,ValueError):pass
    EXPORTS.mkdir(mode=0o700,exist_ok=True);f=EXPORTS/f'bugs-{re.sub(r"[^a-z0-9]+","-",host(first))[:36]}-{time.strftime("%Y%m%d-%H%M%S")}.html'
    f.write_text(page(pages,dead,n,first,notes,time.monotonic()-t0));f.chmod(0o600)
    al=[f for p in pages for f in p['found']];top={}
    for x in sorted(al,key=lambda x:ORDER[x['level']]):top[x['kind']]=top.get(x['kind'],0)+1
    out(done=True,file=str(f),pages=len(pages),links=n,n=len(al),high=sum(x['level']=='high' for x in al),top=list(top.items())[:3],host=host(first),seconds=round(time.monotonic()-t0))
if __name__=='__main__':
    os.umask(0o077);aio.run(main(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else 'page'))
