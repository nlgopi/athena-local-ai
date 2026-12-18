"""Web search for Athena's browser.

Google, Brave, Startpage and others show automated browsers a CAPTCHA, and Bing feeds them junk, so searches use
the public, no-key search endpoints that Hermes itself ships with (plugins/web/keyless_mcp.py). Two are asked at
once and the first good answer wins. Only the search words are sent: no name, location or account.
"""
import json,re,ssl,uuid,time,urllib.request,concurrent.futures as cf
from urllib.parse import urlsplit
import certifi
_TLS=ssl.create_default_context(cafile=certifi.where())
_SESSION=uuid.uuid4().hex
AGENT='hermes-agent'
def _post(url,body,headers=None,timeout=7):
    h={'Content-Type':'application/json','Accept':'application/json, text/event-stream','User-Agent':AGENT,**(headers or {})}
    with urllib.request.urlopen(urllib.request.Request(url,json.dumps(body).encode(),h),timeout=timeout,context=_TLS) as r:
        return r.read(3000000).decode('utf-8','replace')
def _mcp(url,tool,args):
    raw=_post(url,dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=tool,arguments=args)))
    chunks=[raw] if raw.lstrip().startswith('{') else [l[6:] for l in re.split(r'\r\n|\r|\n',raw) if l.startswith('data: ')]
    for c in chunks:
        try:d=json.loads(c)
        except ValueError:continue
        if d.get('error') or (d.get('result') or {}).get('isError'):raise IOError('search refused')
        for part in (d.get('result') or {}).get('content') or []:
            if part.get('text'):return part['text']
    raise IOError('no search answer')
def exa(q,n):
    rows=[]
    for block in _mcp('https://mcp.exa.ai/mcp','web_search_exa',dict(query=q,numResults=n)).split('\n---\n'):
        get=lambda k:(re.search(r'(?m)^\s*'+k+r':\s*(.*)$',block) or ['',''])[1].strip()
        if get('URL'):rows.append((get('Title'),get('URL'),' '.join(block.split('Highlights:',1)[-1].split())[:300] if 'Highlights:' in block else ''))
    return rows
def parallel(q,n):
    d=json.loads(_mcp('https://search.parallel.ai/mcp','web_search',dict(objective=q,search_queries=[q],session_id=_SESSION)))
    return [(r.get('title') or '',r.get('url') or '',' '.join(' '.join(r.get('excerpts') or []).split())[:300]) for r in d.get('results') or []]
def keenable(q,n):
    d=json.loads(_post('https://api.keenable.ai/v1/search/public',dict(query=q,max_results=n),{'X-Keenable-Title':AGENT}))
    return [(r.get('title') or '',r.get('url') or '',' '.join((r.get('snippet') or r.get('description') or '').split())[:300]) for r in d.get('results') or []]
def _key(u):
    p=urlsplit(u);return (p.hostname or '').removeprefix('www.').removeprefix('m.')+p.path.rstrip('/')
def search(q,n=10,grace=.45):
    """Merged results as (title,url,snippet). Waits briefly for the second source once one has answered."""
    q=' '.join(q.split())[:200]
    pool=cf.ThreadPoolExecutor(3);t0=time.monotonic()
    jobs={pool.submit(f,q,8):f.__name__ for f in (exa,keenable,parallel)}
    got={}
    try:
        while len(got)<len(jobs) and time.monotonic()-t0<8:
            left=[f for f in jobs if f not in got]
            done,_=cf.wait(left,timeout=.05)
            for f in done:
                try:got[f]=f.result()
                except Exception:got[f]=[]
            good=[f for f in got if got[f]]
            if good:
                first=locals().get('first') or time.monotonic()
                if len(good)>1 or time.monotonic()-first>grace:break
    finally:pool.shutdown(wait=False,cancel_futures=True)
    by={jobs[f]:r for f,r in got.items()}
    lists=[by[k] for k in ('exa','keenable','parallel') if by.get(k)]
    out=[];seen=set();hosts={}
    for i in range(8):
        for rows in lists:
            if i>=len(rows):continue
            title,url,text=rows[i];h=(urlsplit(url).hostname or '').removeprefix('www.')
            if not url.startswith(('https://','http://')) or h.endswith('keenable.ai') or _key(url) in seen or hosts.get(h,0)>=2:continue
            seen.add(_key(url));hosts[h]=hosts.get(h,0)+1
            out.append((' '.join(title.split())[:120] or h,url,text))
    return out[:n]
