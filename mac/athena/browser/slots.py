"""Days and times on booking pages, worked out from what the page really offers (2026-12-17).
The model never picks a date or time: either the person's words single one out here, or Athena asks."""
import datetime as dt,re
MONTHS='january february march april may june july august september october november december'.split()
DAYS='monday tuesday wednesday thursday friday saturday sunday'.split()
MON=r'(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)'
CLOCK=re.compile(r'(?i)^\W*(\d{1,2})(?:[:.](\d\d))?\s*([ap])?\.?(?:m\b)?\.?')
month=lambda s:next(i for i,m in enumerate(MONTHS,1) if m.startswith(s.lower()[:3]))
say_day=lambda d:f'{DAYS[d.weekday()].title()} the {d.day}{"th" if 10<d.day<20 else {1:"st",2:"nd",3:"rd"}.get(d.day%10,"th")}'
say_time=lambda m:f'{(m//60-1)%12+1}{":%02d"%(m%60) if m%60 else ""} {"am" if m<720 else "pm"}'
def days(xs,text,today):
    """[(date, control)] for the clickable days of a calendar or day strip."""
    head=re.search(r'(?i)\b'+MON+r'\.?,? (20\d\d)\b',text);out=[]
    for x in xs:
        if x['nav'] or x['field'] or x['drop'] or x['opts'] or len(x['label'])>60:continue
        t=x['label'];d=None
        m=re.search(r'(?i)\b'+MON+r'\.? (\d{1,2})(?:st|nd|rd|th)?\b(?:,? (20\d\d))?',t) or None
        n=re.search(r'(?i)\b(\d{1,2})(?:st|nd|rd|th)? '+MON+r'\b(?:,? (20\d\d))?',t) if not m else None
        try:
            if m or n:
                mo,da,y=(month(m[1]),int(m[2]),m[3]) if m else (month(n[2]),int(n[1]),n[3])
                d=dt.date(int(y or today.year),mo,da)
                if not y and (today-d).days>60:d=d.replace(year=today.year+1)
            else:
                q=re.fullmatch(r'(?i)\W*(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\W+)?(\d{1,2})(?:st|nd|rd|th)?\W*(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*)?\W*',t)
                if q:
                    if head:d=dt.date(int(head[2]),month(head[1]),int(q[1]))
                    elif re.search('[a-z]',t,re.I):
                        d=today.replace(day=int(q[1]))
                        if d<today:d=(today.replace(day=1)+dt.timedelta(days=32)).replace(day=int(q[1]))
        except ValueError:d=None
        if d and d>=today:out.append((d,x))
    seen={};[seen.setdefault(d,x) for d,x in out];return sorted(seen.items(),key=lambda r:r[0]) if len(seen)>=2 else []
def want_day(said,open_days,today):
    """(date or None, asked): the day these words point to among the open ones, and the day they asked for if it isn't open."""
    t=said.lower();f=lambda d:(d,None) if d in open_days else (None,d)
    if not open_days:return None,None
    if re.search(r'\bday after tomorrow\b',t):return f(today+dt.timedelta(days=2))
    if re.search(r'\btomorrow\b',t):return f(today+dt.timedelta(days=1))
    if re.search(r'\b(?:today|tonight|this (?:morning|afternoon|evening))\b',t):return f(today)
    m=re.search(r'\b'+MON+r'\.? (?:the )?(\d{1,2})(?:st|nd|rd|th)?\b',t);n=re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? '+MON+r'\b',t) if not m else None
    if m or n:
        mo,da=(month(m[1]),int(m[2])) if m else (month(n[2]),int(n[1]))
        try:
            d=dt.date(today.year,mo,da);return f(d if d>=today else d.replace(year=today.year+1))
        except ValueError:return None,None
    m=re.search(r'\b(?:the )?(\d{1,2})(?:st|nd|rd|th)\b',t)
    if m:
        hit=next((d for d in open_days if d.day==int(m[1])),None)
        if hit:return hit,None
        try:
            d=today.replace(day=int(m[1]));return None,d if d>=today else (today.replace(day=1)+dt.timedelta(days=32)).replace(day=int(m[1]))
        except ValueError:return None,None
    k=next((i for i,w in enumerate(DAYS) if re.search(r'\b'+w+r'\b',t)),None)
    if k is not None:
        near=today+dt.timedelta(days=(k-today.weekday())%7)
        if re.search(r'\bnext '+DAYS[k],t) and (near-today).days<7-today.weekday():near+=dt.timedelta(days=7)
        if near in open_days:return near,None
        return None,near
    if re.search(r'\bweekend\b',t):
        hit=[d for d in open_days if d.weekday()>4];return (hit[0],None) if len(hit)==1 else (None,None)
    if re.search(r"\b(?:earliest|soonest|first available|as soon as possible|any ?day|next available|asap)\b",t):return open_days[0],None
    return None,None
def times(xs):
    out={}
    for x in xs:
        m=CLOCK.match(x['label']) if not (x['nav'] or x['field'] or x['drop'] or x['opts']) and len(x['label'])<40 else None
        if not m or not (m[2] or m[3]) or int(m[1])>23 or m[2] and int(m[2])>59:continue
        h=int(m[1]);h=h%12+(12 if m[3].lower()=='p' else 0) if m[3] else h
        out.setdefault(h*60+int(m[2] or 0),x)
    return sorted(out.items())
def want_time(said,offered):
    """(minutes or None, nearest few when the asked time isn't offered, what they asked)."""
    t=said.lower();part=lambda a,b:[m for m in offered if a<=m<b]
    if re.search(r"\b(?:any ?time|earliest|soonest|first (?:one|available|slot)|no preference|whenever|doesn't matter)\b",t):pool=offered
    else:pool=None
    for w,a,b in (('morning',0,720),('noon|midday|lunch',690,810),('afternoon',720,1020),('evening|tonight|after work',1020,1440)):
        if re.search(r'\b(?:'+w+r')\b',t):
            p=part(a,b)
            if pool is not None and p:return p[0],[],''
            if pool is None and not re.search(r'\d',re.sub(r'\d+(?:st|nd|rd|th)','',t)):return (p[0],[],'') if len(p)==1 else (None,p,w.split('|')[0])
    if pool:return pool[0],[],''
    t=re.sub(r'\b\d{1,2}(?:st|nd|rd|th)\b|\b'+MON+r'\.? \d{1,2}\b|\b\d{1,2} '+MON+r'\b','',t)
    words='one two three four five six seven eight nine ten eleven twelve'.split()
    t=re.sub(r'\b(?:at|around|about|by) ('+'|'.join(words)+r')\b',lambda m:'at '+str(words.index(m[1])+1),t);t=re.sub(r'\b('+'|'.join(words)+r")(?= ?(?:thirty|fifteen|forty[- ]five|o'?clock|[ap]\.?m))",lambda m:str(words.index(m[1])+1),t);t=re.sub(r'(\d) ?thirty',r'\1:30',t);t=re.sub(r'(\d) ?forty[- ]five',r'\1:45',t);t=re.sub(r'(\d) ?fifteen',r'\1:15',t);t=re.sub(r'half past (\d+)',r'\1:30',t)
    m=re.search(r"\b(\d{1,2})(?:[:.](\d\d))?\s*(?:(a|p)\.?m\b|o'?clock)",t) or re.search(r'\b(\d{1,2})[:.](\d\d)()\b',t) or re.search(r'\b(?:at|around|about|by) (\d{1,2})()()\b',t) or re.fullmatch(r'\W*(\d{1,2})()()\W*',t)
    if not m or int(m[1])>23:return None,[],''
    h,mi=int(m[1]),int(m[2] or 0);opts=[h%12*60+mi+(720 if m[3]=='p' else 0)] if m[3] else [h*60+mi] if h>12 else [h%12*60+mi,h%12*60+mi+720]
    hit=[o for o in opts if o in offered]
    if len(hit)==1:return hit[0],[],''
    aim=opts[0] if len(opts)==1 else min(opts,key=lambda o:min([abs(o-x) for x in offered] or [0]))
    return None,sorted(sorted(offered,key=lambda x:abs(x-aim))[:3]),say_time(aim)
def some(vals,f,n=6):
    """A short spoken list; a long one is given as its range."""
    v=[f(x) for x in vals[:n]];return ', '.join(v)+(', and more' if len(vals)>n else '')
