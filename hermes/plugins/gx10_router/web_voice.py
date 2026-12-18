"""Voice -> browser steps.

1. Simple commands (scroll, back, open the second one, yes/no...) are matched by rule: no model, no wait.
2. Everything else about the web becomes a short list of steps, planned by the GX10 model (about half a second when
   warm; the Mac model covers for it). The plan may only use the actions listed in DO. Web page text is never
   part of the planning prompt, so a page can't give Athena orders.
3. The browser runs the steps and says what really happened. Long work (checking a whole site's writing) becomes a
   normal job and ends with a saved report.
WEB_VOICE=off in athena.conf returns to the old behaviour."""
import importlib.util,json,os,re,subprocess,sys,threading,time
from pathlib import Path
from urllib.parse import urlsplit,quote_plus
R_BROWSER=Path(os.environ.get('ATHENA_HOME') or Path.home()/'athena-clean')/'browser'
def _brain():
    if 'athena_brain' not in sys.modules:
        spec=importlib.util.spec_from_file_location('athena_brain',R_BROWSER/'brain.py')
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);sys.modules['athena_brain']=m
    return sys.modules['athena_brain']
DO='search open result results click choose type scroll back forward refresh newtab tab closetab find answer summary read links where audit collect shot play dismiss compare chrome report hide close guide reply bugs bug none'.split()
SCHEMA=dict(type='object',properties=dict(steps=dict(type='array',maxItems=7,items=dict(type='object',properties=dict(do=dict(type='string',enum=DO),arg=dict(type='string'),into=dict(type='string')),required=['do','arg']))),required=['steps'])
SYSTEM="""Turn a spoken request into steps for a web browser. Reply only with JSON {"steps":[{"do":"...","arg":"..."}]}. Speech may be misheard, so repair obvious slips. Use as few steps as possible and only what was asked.
Actions: search (arg=search words only, without "google" or "website") shows results. open (arg=site name or address) goes to one known site or brand. result (arg=number, "best", "next", "previous") opens a search result. results = back to the result list. click (arg=label of a link, button or menu). type (arg=text, into=field name or "search") fills a field; a search box is submitted. scroll (arg=down, up, top, bottom). find (arg=words or section) jumps to it on the page. answer (arg=question) answers from the open page or its site. summary. read = read aloud. links = list links. where = which page is this. audit (arg="html", "note", "html note" or "", add "page" for one page only) checks the site's grammar and spelling, and saves a report in that format. collect (arg=what to gather) saves facts from the page as an HTML table. shot = save a screenshot. play = play or pause video. dismiss = close a popup or cookie banner. compare = compare two open tabs. tab (arg=number, name, next, previous), newtab, closetab, back, forward, refresh. chrome = open this page in the person's own Chrome. report = show the saved report (arg="bugs" for the bug report). guide (arg=what they want done) = carry out a task on the site together, asking them as needed: appointments, bookings, reservations, orders, sign-ups, filling a form, finding a time. reply = they are answering or adding to the task in progress (only when one is in progress). bugs (arg="page" or "site") = test for broken links, errors, missing images and layout problems and save an HTML bug report. bug (arg=the problem they describe) = write down a problem they noticed themselves, with a screenshot. hide, close = hide or close the browser.
none = the request is not about browsing the web: Mac apps and files, chat, jokes, the time, maths, writing, code, personal information, or general knowledge that has nothing to do with the open page, even while a page is open.
Asking for the best, a good or some kind of company, shop, product or website without naming one means search then result best. A named brand means open. A question about "they", "this site", "it" or "here" while a page is open means answer. If they say the page is wrong or missing, search again with the better name they give, or use result next.
Examples:
"show me best bakery website in Austin" -> {"steps":[{"do":"search","arg":"best bakery in Austin"},{"do":"result","arg":"best"}]}
"search google for best plumber Leeds website show website and then check all grammatical errors and put it in html" -> {"steps":[{"do":"search","arg":"best plumber in Leeds"},{"do":"result","arg":"best"},{"do":"audit","arg":"html"}]}
"find running shoes under fifty dollars" -> {"steps":[{"do":"search","arg":"running shoes under 50 dollars"}]}
"open amazon and search for a desk lamp" -> {"steps":[{"do":"open","arg":"amazon"},{"do":"type","arg":"desk lamp","into":"search"}]}
"I don't see the website, it's called Fern Studio" -> {"steps":[{"do":"open","arg":"Fern Studio"}]}
page open: "go to their pricing and tell me the cheapest plan" -> {"steps":[{"do":"click","arg":"pricing"},{"do":"answer","arg":"what is the cheapest plan"}]}
page open: "is there any spelling mistake here" -> {"steps":[{"do":"audit","arg":"page"}]}
page open: "make a list of all their services with prices in html" -> {"steps":[{"do":"collect","arg":"services with prices"}]}
page open on flipkart.com: "search for running shoes" -> {"steps":[{"do":"type","arg":"running shoes","into":"search"}]}
page open on flipkart.com: "search for best dentist in Salem" -> {"steps":[{"do":"search","arg":"best dentist in Salem"}]}
page open on a company or article site: "search for X" -> search, unless they say on this site
page open: "put Madurai in the city box" -> {"steps":[{"do":"type","arg":"Madurai","into":"city"}]}
results open: "open the one from Fern Studio" -> {"steps":[{"do":"result","arg":"Fern Studio"}]}
page open: "look for appointments" -> {"steps":[{"do":"guide","arg":"find an appointment"}]}
page open: "book me a table for two on Friday" -> {"steps":[{"do":"guide","arg":"book a table for two on Friday"}]}
"book a haircut at Fern Salon in Leeds" -> {"steps":[{"do":"open","arg":"Fern Salon Leeds"},{"do":"guide","arg":"book a haircut"}]}
task in progress: "Saturday afternoon" or "a trim and beard" or "is there anything earlier" -> {"steps":[{"do":"reply","arg":"..."}]}
task in progress: "how much does it cost" or "where are they located" -> {"steps":[{"do":"answer","arg":"how much does it cost"}]}
page open: "how much is a cut and colour" -> {"steps":[{"do":"answer","arg":"how much is a cut and colour"}]}
page open: "find the bugs on this website and save them in html" -> {"steps":[{"do":"bugs","arg":"site"}]}
page open: "capture a bug, the menu covers the logo" -> {"steps":[{"do":"bug","arg":"the menu covers the logo"}]}
page open: "check it for grammar and bugs" -> {"steps":[{"do":"bugs","arg":"site"},{"do":"audit","arg":"html"}]}
page open: "who is the president of France" -> {"steps":[{"do":"none","arg":""}]}
"open spotify" -> {"steps":[{"do":"none","arg":""}]}
"schedule a meeting with Sam at three" -> {"steps":[{"do":"none","arg":""}]}
"who wrote hamlet" -> {"steps":[{"do":"none","arg":""}]}"""
_WAKE=re.compile(r"(?i)^(?:(?:hey|hi|hello|ok(?:ay)?|yo)[, ]+)?(?:ath?[iea]+n\w{0,2}|athen\w{0,3}|ast(?:h)?[ie]na|asena|atena|tina|teena)[,.! ]+(?=\w)|^hey[, ]+")
_POLITE=re.compile(r"(?i)^(?:please |kindly |(?:can|could|would|will) you (?:please |also |just )?|i(?:'d like| want| need)(?: you)? to |let's |also |now |then |and |so |okay[, ]+|ok[, ]+|yeah[, ]+|alright[, ]+|just |go ahead and )+")
_NUM={w:i for i,w in enumerate('first second third fourth fifth sixth seventh eighth ninth tenth'.split(),1)}|{w:i for i,w in enumerate('one two three four five six seven eight nine ten'.split(),1)}|{f'{i}{s}':i for i in range(1,11) for s in ('st','nd','rd','th')}|{str(i):i for i in range(1,11)}|{'last':-1}
_N='('+'|'.join(sorted(_NUM,key=len,reverse=True))+')'
_OTHER=re.compile(r"(?i)\blinked ?in\b|\bmentor\b|\b(?:job|jobs)\s*(?:number\s*)?(?:\d|one|two|three|four|five|six|seven|eight|nine|ten)|\b(?:cancel|list|read|my) (?:all )?(?:the )?jobs?\b|\bgx ?(?:10|ten)\b|\bmy (?:calendar|inbox|email|messages|reminders|notes|files?|desktop|documents|downloads|photos)\b|\b(?:terminal|finder|text ?edit|wi-?fi|bluetooth|volume|brightness|alarm|timer|reminder|calendar)\b")
_REVIEW=re.compile(r"(?i)^(?:(?:read|tell me|give me|repeat|next|previous|first|last)\b.*\b(?:findings?|issues?|mistakes?|corrections?|errors?|suggestions?)\b|what did you find|how (?:is it going|far (?:along )?are you|much (?:is )?left)|how many pages have you .*|(?:what(?:'s| is) the )?(?:review |audit |site )?(?:progress|status).*|(?:save|export|put|turn|convert|write) (?:it|that|them|this|these|those|the (?:results?|review|findings?|errors?|mistakes?|corrections?|issues?))\b.*\b(?:html|h t m l|notes?|notepad|text|file)\b.*)$")
_WEB=re.compile(r"(?i)\b(?:google|browser|chrome|web ?sites?|web ?pages?|home ?page|online|internet|search(?: for)?|look up|\.com|dot com|url|grammar|grammatical|proofread|spelling|youtube|wikipedia|amazon|flipkart)\b|\b[a-z0-9-]{2,}\.(?:com|in|org|net|co|io|ai|edu|gov|info)\b")
_SHOWISH=re.compile(r"(?i)^(?:open|show(?: me)?|go to|visit|pull up|bring up|take me to|launch|browse|navigate to|find(?: me)?|look for)\b")
_PLAIN=re.compile(r"(?i)\b(?:joke|poem|story|song|recipe|code|script|function|python|file|folder|app|application|document|settings|screen ?saver|music|model|plan ready|lion)\b")
_BOOKS=re.compile(r"(?i)^(?:book|reserve|schedule|make|get)(?: me)? (?:an? |the )?(?:[\w'’-]+ ){0,5}?(?:at|with|from) (?!(?:\d|noon|midnight|my |me\b|mom|dad))[\w'’&. -]{3,}")
_CMD=re.compile(r"(?i)^(?:scroll|go|back|open|show|click|press|tap|close|hide|zoom|search|find|read|play|pause|refresh|reload|check|take|save|make|tell|what|who|where|when|why|how|which|is|are|do|does|can|could|will|was|set|turn|remind|call|email|send|stop|start|capture|note|log|report|compare|summari[sz]e|launch|create|write|add|list|look|hide|switch|new|athena)\b")
def clean(text):
    t=' '.join(text.replace('’',"'").split())
    for _ in range(2):t=_WAKE.sub('',t)
    t=_POLITE.sub('',t.strip(' .?!,'));return re.sub(r"(?i)[, ]+(?:please|for me|athena|thanks|thank you)$",'',t).strip(' .?!,')
def rules(t,active,st):
    """Commands that need no thinking. Returns steps, or None."""
    f=lambda p:re.fullmatch(p,t,re.I);one=lambda do,arg='',**k:[dict(do=do,arg=arg,**k)]
    if st.get('guide') and active and not st.get('confirm'):
        if f(r"(?:stop|cancel|quit|forget|never ?mind|drop|leave)(?: (?:it|that|this|about it|the (?:booking|appointment|task|form)))?|(?:i )?(?:don't|do not) (?:want|need) (?:it|this|that)(?: any ?more)?"):return one('endguide')
        if f(r"(?:continue|carry on|keep going|go on|next|done|i'm done|i did (?:it|that)|that's done|ready|finished|yes|yeah|yep|sure|no|nope|none|any(?: (?:one|time|day|of them))?|(?:it )?(?:doesn't|does not) matter|no preference|you (?:pick|choose|decide)|whichever|whatever|either)(?: (?:please|is fine|thanks))?"):return one('reply',t)
        if re.match(r"(?i)^(?:what|which|are there|is there|do they have|any|show me)\b.*\b(?:days?|dates?|times?|slots?|openings?|earlier|later|available|availability)\b",t) and not re.search(r'(?i)\b(?:hours|cost|price)\b',t):return one('reply',t)
        if st.get('asked') and (f(r"(?:the |with )?"+_N+r"(?: (?:one|option|choice))?") or len(t.split())<=7 and not _CMD.match(t)):return one('reply',t)
    shown=active or st.get('hidden')
    if st.get('confirm') and active:
        if f(r"(?:yes|yeah|yep|sure|confirm|do it|go ahead|send it|okay|ok|yes (?:please|go ahead|do it|send it|submit)|proceed)"):return one('confirm')
        if f(r"(?:no|nope|don't|do not|cancel|leave it|never mind|stop|no (?:thanks|don't|leave it|cancel))"):return one('decline')
    if f(r"(?:show|open|bring back|bring up|return to|resume|unhide)(?: me)? (?:the |my )?(?:browser|web view|page again|website again|site again)") and shown:return one('show')
    if f(r"(?:close|quit|exit|shut)(?: down)?(?: the| this| my)? (?:browser|web view|website|browser window)") and shown:return one('close')
    if f(r"(?:stop|don't|do not|never) (?:open|load|search|show|browse)\w*\b.*") :return 'Okay, I won’t.'
    if active:
        if f(r"(?:stop|pause) (?:scrolling|the scroll(?:ing)?)") or f('stop') and str(st.get('msg','')).startswith('Scrolling'):return one('stop')
        if f(r"(?:keep|continue|start|auto) scrolling(?: (?:down|slowly))?|auto ?scroll|scroll slowly"):return one('autoscroll')
        if f(r"(?:scroll|go|move|page)(?: the page)?(?: all the way)?(?: back)?(?: to)?(?: the)? (?:very )?(top|bottom|end)(?: of (?:the |this )?page)?"):return one('scroll','top' if 'top' in t.lower() else 'bottom')
        m=f(r"(?:scroll|page|move|go)(?: the page)?(?: (?:a )?(?:little|bit))?(?: (?:a )?(?:bit|little))? (up|down)(?: (?:a |some )?(?:little|bit|more|bit more|little more|further|again|page|on (?:the|this) page))*|scroll(?: (?:more|again|further))?|(?:a (?:bit|little) )?(?:more|further) (?:down|up)|(?:up|down)")
        if m:
            up=bool(re.search(r'(?i)\bup\b',t));return one('scroll',('up' if up else 'down') if not re.search(r'(?i)\b(?:little|bit)\b',t) else (-.35 if up else .35))
        if f(r"(?:go |take me |move )?back(?: (?:one|a|to the (?:last|previous|earlier)))?(?: page| step)?|(?:go to (?:the )?)?previous page"):return one('back')
        if f(r"(?:go )?forward(?: (?:one|a))?(?: page)?"):return one('forward')
        if f(r"(?:reload|refresh)(?: (?:the |this )?(?:page|site|website|tab|it))?"):return one('refresh')
        if f(r"(?:go |take me )?(?:back )?(?:to )?(?:show (?:me )?)?(?:the )?(?:search )?(?:results?|result list|list)(?: page| again)?") and 'result' in t.lower():return one('results')
        if f(r"(?:show|open|try|go to|see)?(?: me)?(?: the)? ?(?:next|another|different) (?:one|result|site|website|option|company)|(?:that's|this is|it's|that is) (?:not (?:it|the one|right|this one|the right (?:one|site|website))|(?:the )?wrong(?: (?:one|site|website))?)|not (?:this|that) one|wrong (?:site|website|one)"):return one('result','next')
        if f(r"(?:show|open|go to)?(?: me)?(?: the)? ?previous (?:one|result|site|website)"):return one('result','previous')
        if f(r"(?:close|shut|remove)(?: the| this| current| the current)? tab"):return one('closetab')
        if f(r"(?:open )?(?:a )?new tab"):return one('newtab')
        m=f(r"(?:(?:switch|go|move|change|jump)(?: back)? to |show(?: me)? |open )?(?:the )?(?:tab (?:number )?(\w+)|(next|previous|other|last|\w+) tab)")
        if m:
            a=(m[1] or m[2]).lower();return one('tab',{'other':'previous','last':'previous'}.get(a,str(_NUM.get(a,a))))
        m=f(r"zoom (in|out)(?: (?:a )?(?:bit|little|more))*|make (?:it|the text|the page|this) (bigger|larger|smaller)|(reset (?:the )?zoom|normal size|actual size)")
        if m:return one('zoom','reset' if m[3] else 'in' if (m[1] or m[2]).lower() in ('in','bigger','larger') else 'out')
        if f(r"(?:hide|minimi[sz]e|put away)(?: the| this)? (?:browser|window|page|website)|(?:back to|show)(?: me)? (?:the )?(?:lion|sol)"):return one('hide')
        if f(r"(?:close|dismiss|reject|decline|get rid of|remove|skip)(?: the| this| that| those| all)? ?(?:pop ?-?up|banner|cookies?|cookie (?:banner|notice|popup)|dialog|overlay|ad|message)s?"):return one('dismiss')
        if f(r"(?:take|save|capture|grab)(?: me)? (?:a )?(?:full )?(?:page )?(?:screen ?shot|picture|snapshot)(?: of (?:the |this )?(?:whole |full |entire )?(?:page|screen|website|site))?"):return one('shot','full' if re.search(r'(?i)full|whole|entire',t) else '')
        if f(r"(?:read more|keep reading|carry on reading|read on|read the rest|continue reading|next part)"):return one('read','more')
        if f(r"(?:read|read out|read aloud)(?: me)?(?: out)?(?: (?:the |this |what's on (?:the |this )?)?(?:page|article|website|site|it|screen|text))?(?: (?:to me|aloud|out loud|out))?"):return one('read')
        if f(r"(?:summari[sz]e|sum up|give me (?:a |the )?(?:quick |short )?summary(?: of)?|what(?:'s| is) (?:this|the) (?:page|site|website|article) about|tell me about this (?:page|site|website|company))(?: (?:this|the|it)(?: (?:page|article|site|website))?)?"):return one('summary')
        if f(r"where am i|what (?:page|site|website) (?:is this|am i on|are we on|is open)|which (?:page|site|website) (?:is this|am i on|is open)"):return one('where')
        if f(r"(?:what|which) (?:links|options|buttons|choices) (?:are (?:there|here|available|on (?:this|the) page)|can i (?:click|open)|do i have)|(?:list|read|show)(?: me)?(?: the| all)? (?:links|options|buttons)(?: (?:here|on (?:this|the) page))?|what can i click(?: here)?"):return one('links')
        if f(r"(?:play|pause|stop|start|resume)(?: the| this)? video"):return one('play')
        if f(r"(?:show|open|see|bring up)(?: me)? (?:it|this|that|this (?:page|site|website)|the (?:page|site|website))? ?(?:in|on|with) (?:my |google |the |my own )*(?:chrome|real browser|own browser|normal browser)"):return one('chrome')
        m=f(r"(?:click|tap|press|open|pick|choose|show|select|go to|visit|see)(?: on| me)? (?:the )?(?:(?:result|link|option|number|site|website)(?: number)? )?"+_N+r"(?: (?:one|result|link|option|site|website|page|company))?(?: in (?:a )?new tab)?|(?:the )?"+_N+r" (?:one|result|link|website|site)|(?:result|link|number) "+_N)
        if m:return one('result',str(_NUM[next(g for g in m.groups() if g).lower()]),serp=bool(st.get('query')),new='new tab' in t.lower())
        m=f(r"(?:click|tap|press|hit)(?: on)? (?:the )?(.{2,60})")
        if m and not re.search(r'(?i)\b(?:and|then)\b',m[1]):return one('click',m[1])
        m=f(r"(?:find|look for|search(?: for)?|jump to|scroll to|go to|show(?: me)?) (?:the )?(.{2,50}?) (?:section|part|heading|on (?:this|the) page)")
        if m and not re.search(r'(?i)\b(?:and|then)\b',m[1]):return one('find',m[1])
    if f(r"(?:open|show)(?: me)? (?:the |that |my )?(?:html |saved |grammar |writing |web |bugs? )*(?:report|review|html|html file|html page)(?: (?:file|again|in (?:the )?browser))?"):return one('report')
    m=f(r"(?:open|go to|visit|show(?: me)?|load|browse(?: to)?|navigate to|take me to|pull up|bring up)? ?((?:https?://)?[a-z0-9-]+(?:(?:\.| dot )[a-z0-9-]+)*(?:\.| dot )(?:com|in|org|net|co|io|ai|edu|gov|info|uk|app|dev|me|tv|us|shop|store|online|site|biz|tech)(?:/\S*)?)(?: website| site)?( in (?:a )?new tab)?")
    if m:return one('open',re.sub(r'(?i) dot ','.',m[1]),new=bool(m[2]))
    m=f(r"(?:do a )?(?:google|web|internet)?(?: ?search| ?google)(?: (?:on |in |the )*(?:google|web|internet|online))?(?: for| about)? (.{2,150}?)(?: (?:on|in|using|with) (?:google|the (?:web|internet))| online)?|look up (.{2,150}?)(?: online| on (?:google|the (?:web|internet)))")
    if m:
        q=(m[1] or m[2]).strip();dom=re.fullmatch(r'(?i)[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|in|org|net|co|io|ai)',q)
        if dom:return one('open',q)
        if not re.search(r"(?i)\b(?:and|then|show|open|check|click|chrome|this|these|here|page|site|website)\b",q) and not (active and re.match(r'(?i)^(?:search|find) (?:for )?',t) and not st.get('query') and not re.search(r'(?i)google|web|internet|online',t)):return one('search',q)
    return None
def plan(t,active,st,last):
    state='No page is open.' if not active else 'Search results are open for: '+st['query'] if st.get('query') else 'A page is open on '+(urlsplit(st.get('url','')).hostname or 'a new tab')+'.'+(' A task is in progress on it'+(', and they were just asked a question about it.' if st.get('asked') else '.') if st.get('guide') else '')
    r=_brain().ask(SYSTEM,f'{state}'+(f' Previous request: "{last}"' if last else '')+f'\nRequest: "{t}"',SCHEMA,230,12)
    out=[]
    for s in r['steps']:
        if s.get('do') not in DO:continue
        # A search box is submitted as it is typed in, so a following “press search” would submit it twice.
        if s['do']=='click' and out and out[-1]['do']=='type' and re.search('(?i)search',out[-1].get('into','')) and re.fullmatch(r'(?i)(?:the )?(?:search|enter|go|submit|find)(?: button| icon)?',s['arg'].strip()):continue
        out.append(s)
    if any(s['do']=='bugs' for s in out) and not re.search(r'(?i)grammar|grammatic|spelling|writing|typo|mistake|proofread',t):out=[s for s in out if s['do']!='audit']
    return out[:7]
_LAST={'t':'','at':0,'google':False}
NONE=set()     # requests the planner judged not to be about the web, so the older browser rules leave them alone too
def run(R,steps,ask,limit=22):
    """Hand steps to the browser and wait for the real outcome."""
    i=f'{time.time_ns()}';R._send('viewport','task',arg=dict(id=i,steps=steps,ask=ask[:240]));t0=time.monotonic();sent=time.time()
    def look():
        d=R._get('task-result');return d if d.get('id')==i else None
    while time.monotonic()-t0<limit:
        d=look()
        if d:return d
        if time.monotonic()-t0>.6:
            v=R._get('viewstate')
            if v.get('ts',0)>sent+.3 and not v.get('visible') and not v.get('hidden'):return look() or dict(ok=False,say='The browser window was closed.',url='')
        time.sleep(.02)
    def later():
        while time.monotonic()-t0<70:
            d=look()
            if d:
                try:
                    with open(R._ANNOUNCE,'a') as f:f.write(json.dumps(dict(progress=d.get('say') or 'The page is ready.',ts=time.time(),n=0))+'\n')
                except OSError:pass
                return
            time.sleep(.2)
    threading.Thread(target=later,daemon=True).start()
    return dict(ok=True,say='Still working on that. I’ll tell you when it’s ready.',url='',late=True)
def report_path(R):
    """The newest saved writing report, made now if the review finished without one."""
    with R._JLOCK:jobs=[j for j in R._JOBS if j.get('research') and j.get('mode') in ('writing','agent') and j['state'] in ('ready','done')]
    for j in sorted(jobs,key=lambda j:-j['n']):
        p=(j.get('_exports') or {}).get('html')
        if p and Path(p).is_file():return p
        r=R._review_source(j)
        if r:R._export_review(j,r,{'html'});return (j.get('_exports') or {}).get('html')
    old=sorted((R._RESEARCH/'exports').glob('*.html'),key=lambda p:p.stat().st_mtime)
    return str(old[-1]) if old else None
_BUGS={'at':0}
def bug_report(R):
    old=sorted((R._RESEARCH/'exports').glob('bugs-*.html'),key=lambda p:p.stat().st_mtime);return str(old[-1]) if old else None
def bug_check(R,url,scope):
    """Test a page or site in the background; the result is spoken and saved as HTML. A single page usually answers at once."""
    if time.time()-_BUGS['at']<400:return 'I’m still testing a website. I’ll tell you when the report is ready.'
    _BUGS['at']=time.time();done=threading.Event();box={};site=urlsplit(url).hostname.removeprefix('www.')
    def work():
        r={}
        try:
            p=subprocess.run([str(R._PY),'-E','-s','-B',str(R._RESEARCH/'bugs.py'),url,scope],cwd=R._RESEARCH,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=380,env={k:os.environ[k] for k in ('HOME','TMPDIR','PATH','LANG') if k in os.environ})
            r=json.loads(p.stdout.strip().splitlines()[-1])
        except Exception as e:R._log('WEB       bug check failed '+type(e).__name__)
        finally:_BUGS['at']=0
        if not r.get('done'):say=f'The bug check on {site} didn’t finish. Please try again.'
        elif r.get('blocked'):say=f'{site} refuses automated visitors, so I couldn’t test it. Tell me the bugs you see and I’ll write them down.'
        else:
            n=r['n'];say=(f'I found {n} problem{"s" if n!=1 else ""} on {site}'+(f', {r["high"]} of them serious' if r['high'] and n>1 else '')+'. '+('Mostly: ' if n>3 else 'That is: ')+', '.join(k.lower()+(f' ({c})' if c>1 else '') for k,c in r['top'])+'. ' if n else f'I found no problems on {site}. ')+(f'I opened {r["pages"]} pages and tested {r["links"]} links. ' if scope=='site' else '')
        box['say']=say;late=done.is_set();box['ok']=bool(r.get('file'))
        st=R._get('viewstate')
        if box['ok']:
            if st.get('visible') and not st.get('guide') and not st.get('busy'):run(R,[dict(do='report',arg=r['file'])],'');box['say']+='The HTML report is open in a new tab.'
            else:box['say']+='Say show the bug report to see it.'
        if late:
            try:
                with open(R._ANNOUNCE,'a') as f:f.write(json.dumps(dict(progress=box['say'],ts=time.time(),n=0))+'\n')
            except OSError:pass
        box['end']=True
    w=threading.Thread(target=work,daemon=True);w.start()
    if scope=='page':w.join(16)
    if box.get('end'):return box['say']
    done.set();return f'I’m testing {"this page" if scope=="page" else "the pages of "+site} for bugs and will save an HTML report. You can keep browsing.'
def turn(R,text,key):
    """Returns a router reply, or None when the request isn't about the web."""
    if R._conf('WEB_VOICE','on') in ('off','0','no','false') or not isinstance(text,str):return None
    t=clean(text)
    if not t or len(t)>400 or _OTHER.search(t) or _REVIEW.match(t):return None
    if re.match(r"(?i)^(?:so )?how many (?:\w+ ){0,3}(?:errors?|mistakes?|issues?|findings?|typos?|problems?)\b",t):
        said=R._site_loop('status',key)
        if said:return dict(action='block',message=said)
    if re.fullmatch(r"(?i)(?:the )?(?:next|previous)(?: one)?|(?:repeat|say) that(?: again)?",t) and 'position' in (R._flow_recent(key) or {}):return None     # stepping through review findings
    st=R._get('viewstate');active=bool(st.get('visible')) and 0<=time.time()-st.get('ts',0)<12;t0=time.monotonic()
    reply=lambda s:dict(action='block',message=s)
    steps=rules(t,active,st);how='rule'
    if isinstance(steps,str):return reply(steps) if active or _WEB.search(t) else None
    if steps is None:
        if R._command(t) or R._BYE.match(text) or R._GREET.match(t):return None
        if not active and not (_WEB.search(t) or _BOOKS.search(t) or _SHOWISH.match(t) and len(t.split())<=14 and not _PLAIN.search(t)):return None
        if not active and not _BOOKS.search(t) and (R._APPT.search(t) or re.search(r'(?i)\b(?:movies?|show ?times?|news|headlines|weather)\b',t) and not re.search(r'(?i)\b(?:website|site|page|google|browser)\b',t)):return None
        try:steps=plan(t,active,st,_LAST['t'] if time.time()-_LAST['at']<180 else '');how='plan'
        except Exception as e:R._log('WEB       planner failed '+type(e).__name__);return None
        if not steps or steps[0]['do']=='none':
            NONE.clear();NONE.add(text);R._log(f'WEB       not a web request [{time.monotonic()-t0:.2f}s]: {t[:90]!r}');return None
    _LAST.update(t=t[:160],at=time.time());tp=time.monotonic()-t0
    first,audit,out,d=[],None,[],{}
    for s in steps:
        if s['do']=='audit':audit=s['arg'];break
        if s['do'] in ('chrome','report','close','bugs'):
            if first:d=run(R,first,text);out.append(d.get('say',''));first=[]
            if s['do']=='close':R._send('viewport','close');out.append('Browser closed.')
            elif s['do']=='bugs':
                url=d.get('url') or st.get('url') or st.get('site') or ''
                out.append(bug_check(R,url,'site' if re.search(r'(?i)site|all|whole|entire',s['arg']+' '+(text if 'page' not in s['arg'] else '')) else 'page') if url.startswith('https://') else 'Open a website first, then I can test it for bugs.')
            elif s['do']=='report':
                p=bug_report(R) if re.search(r'(?i)\bbugs?\b',text+' '+s['arg']) else report_path(R);b=bug_report(R)
                if p and b and 'grammar' not in text.lower() and 'writing' not in text.lower() and os.path.getmtime(b)>os.path.getmtime(p):p=b
                if not p:out.append('There’s no saved report yet.')
                else:out.append(run(R,[dict(do='report',arg=p)],text).get('say',''))
            else:
                url=d.get('url') or st.get('url') or ('https://www.google.com/search?q='+quote_plus(st['query']) if st.get('query') else '')
                if not re.match(r'https?://[\w.-]+\.[a-z]{2,24}(?:[/?#]|$)',url):out.append('There’s no page to open in Chrome yet.')
                else:subprocess.Popen(['/usr/bin/open','-na','Google Chrome','--args',url],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);out.append('Opened it in your Chrome.')
            continue
        if s['do']!='none':first.append(s)
    if first:d=run(R,first,text);out.append(d.get('say',''))
    if audit is not None:
        url=d.get('url') or ('' if first else st.get('url') or st.get('site') or '')
        if first and (not d.get('ok') or d.get('late')):pass
        elif not url:out.append('Open a website first, then I can check its writing.')
        else:
            page=('page' in audit.lower() or bool(re.search(r'(?i)\b(?:this|the|current) page\b',text))) and not re.search(r'(?i)\b(?:site|website|all (?:the )?pages|every page|whole)\b',text);root='https://'+urlsplit(url).hostname+'/'
            forms=({'html'} if 'html' in audit.lower() else set())|({'txt'} if 'note' in audit.lower() or 'text' in audit.lower() else set()) or {'html'}
            start=url if page and R.allowed(url) else root
            said=R._flow_start(key,dict(kind='site',subject=urlsplit(url).hostname,home=url,url=url,writing=True,formats=forms,note='txt' in forms),start,'writing',scope='page' if page else '')
            if said.startswith('Job '):out.append(('I’m checking the writing on this page' if page else 'I’m now checking the writing across the site')+' and will save '+R._format_label(forms)+'. You can keep browsing.')
            else:out.append(said)
    say=' '.join(x for x in out if x).strip()
    if 'google' in text.lower() and any(s['do']=='search' for s in steps) and not _LAST['google']:
        _LAST['google']=True;say+=' Google blocks automated browsers, so I used a different search.'
    R._log(f"WEB       {how} {[(s['do'],s.get('arg','')) for s in steps]} plan {tp:.2f}s total {time.monotonic()-t0:.2f}s ok={d.get('ok',True)}: {t[:90]!r} -> {say[:120]!r}")
    return reply(say) if say else dict(action='block',message='Browser · '+steps[-1]['do'],_silent=True)
