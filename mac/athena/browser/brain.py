"""One small model client for web work. Uses the GX10 when its model is already loaded, otherwise the Mac model
(always loaded) while the GX10 warms up in the background. Standard library only: the router and browser share it."""
import json,http.client,threading,time
import ipaddress,os
from pathlib import Path
MAC='127.0.0.1';KEEP='12h'
def _settings():
    """GX10_HOST, ports and model names from athena.conf. The GX10 is used only at a private address and only when routing is on."""
    conf={}
    try:
        for line in (Path(os.environ.get('ATHENA_HOME') or Path.home()/'athena-clean')/'athena.conf').read_text().splitlines():
            k,eq,v=line.strip().partition('=')
            if eq and not k.startswith('#'):conf[k.strip()]=v.strip().strip('"\'')
    except OSError:pass
    port=lambda k:int(conf[k]) if conf.get(k,'').isdigit() and 0<int(conf[k])<65536 else 11434
    gx=''
    if conf.get('GX10','on')=='on' and conf.get('MAC_ONLY','off')!='on':
        try:
            a=ipaddress.IPv4Address(conf.get('GX10_HOST',''))
            if a.is_private and not a.is_loopback:gx=str(a)
        except ValueError:pass
    return gx,port('GX10_PORT'),conf.get('GX10_MODEL','qwen3.6:35b-a3b'),port('OLLAMA_PORT'),conf.get('MAC_MODEL','qwen3.6:35b-a3b')
GX,GXPORT,MODEL,MACPORT,MACMODEL=_settings()
_seen={'t':0,'hot':False,'warming':0}
def hot(max_age=20):
    """True when the GX10 already holds the model (checked at most every 20 s, 0.25 s limit)."""
    if not GX:return False
    if time.monotonic()-_seen['t']<max_age:return _seen['hot']
    try:
        c=http.client.HTTPConnection(GX,GXPORT,timeout=.25);c.request('GET','/api/ps')
        names=[m['name'] for m in json.load(c.getresponse())['models']];c.close()
        _seen.update(t=time.monotonic(),hot=MODEL in names)
        if not _seen['hot']:warm()
    except Exception:_seen.update(t=time.monotonic(),hot=False)
    return _seen['hot']
def warm():
    """Load the model on the GX10 without waiting for it."""
    if not GX or time.monotonic()-_seen['warming']<60 and _seen['warming']:return
    _seen['warming']=time.monotonic()
    def run():
        try:
            c=http.client.HTTPConnection(GX,GXPORT,timeout=90)
            c.request('POST','/api/generate',json.dumps(dict(model=MODEL,prompt='',keep_alive=KEEP)),{'Content-Type':'application/json'})
            c.getresponse().read();c.close();_seen['t']=0
        except Exception:pass
    threading.Thread(target=run,daemon=True).start()
def _call(host,system,user,schema,limit,timeout):
    body=dict(model=MACMODEL if host==MAC else MODEL,think=False,stream=False,keep_alive=-1 if host==MAC else KEEP,options=dict(temperature=0,seed=17,num_predict=limit),
        messages=[dict(role='system',content=system),dict(role='user',content=user if isinstance(user,str) else json.dumps(user,ensure_ascii=False))])
    if schema:body['format']=schema
    c=http.client.HTTPConnection(host,MACPORT if host==MAC else GXPORT,timeout=timeout)
    try:
        c.request('POST','/api/chat',json.dumps(body).encode(),{'Content-Type':'application/json'})
        r=json.load(c.getresponse())
        if 'message' not in r or r.get('done_reason')=='length' and schema:raise ValueError('incomplete')
        t=r['message']['content']
        return json.loads(t) if schema else t.strip()
    finally:c.close()
def ask(system,user,schema=None,limit=200,timeout=20):
    order=[GX,MAC] if hot() else [MAC]
    for i,h in enumerate(order):
        try:return _call(h,system,user,schema,limit,timeout if i else min(timeout,12 if len(order)>1 else timeout))
        except Exception:
            if h==GX:_seen.update(t=time.monotonic(),hot=False)
            if i==len(order)-1:raise
