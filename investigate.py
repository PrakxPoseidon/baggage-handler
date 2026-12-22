"""Read-only investigation planner with bounded tools and streamed progress."""
import re,json,os,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import chat,portfolio as pf

def providers(pref):
    pref=pref or chat.PROVIDER
    keys={'groq':'GROQ_API_KEY','gemini':'GEMINI_API_KEY','grok':'XAI_API_KEY'}
    choices=['groq','gemini'] if pref in ('auto','groq') else [pref]
    return [p for p in choices if p in keys and os.getenv(keys[p])]

def plan(req,available):
    question=req['question'].lower()
    last=req.get('previous',{})
    follow=bool(last and re.search(r'\b(there|that|those|more|it|these|why|them|instead|same|what about|and)\b',question))
    text=question
    q=dict(last.get('filters',{}) if follow else req.get('filters',{}))
    tag=re.search(r'\b(\d{10})\b',text)
    flight=re.search(r'\bry(\d{3})\b',text)
    historic=bool(req.get('archive') or (follow and last.get('archive')) or
                  re.search(r'202[56]|trend|histor|month|year|recover(ed|able)|portfolio|compare|route|executive|balance|handoff fail',text))
    if tag:historic=tag[1].startswith('804')
    if flight:historic=500<=int(flight[1])<=511
    if re.search(r'open bags|priority|current operations',text) and not tag:historic=False
    if flight and historic:q['route']=pf.ROUTES[int(flight[1])-500]
    if tag and historic:q={'tag':tag[1]}
    elif not follow:q.pop('tag',None)
    aliases={'DEL':'delhi','BOM':'mumbai','BLR':'bengaluru|bangalore','DXB':'dubai','LHR':'london','FRA':'frankfurt','SIN':'singapore'}
    airports=[a for a,k in aliases.items() if re.search(r'\b('+a.lower()+'|'+k+r')\b',text)]
    origins=[a for a in airports if a in pf.STATIONS]
    dests=[a for a in airports if a not in pf.STATIONS]
    if airports:
        q.pop('route',None)
        if origins:q['station']=origins[0] if len(origins)==1 else 'All'
        if dests:q['destination']=dests[0] if len(dests)==1 else 'All'
    if historic and len(origins)==1 and len(dests)==1:
        q['route']=origins[0]+'-'+dests[0]
        q.pop('station',None)
        q.pop('destination',None)
    years=set(re.findall(r'202[56]',text))
    if years:
        span=follow and len(years)==1 and q.get('start','')[:4]==q.get('end','')[:4] and q.get('start') and q.get('end')
        q.update(start=min(years)+ (q['start'][4:] if span else '-01'),
                 end=max(years)+ (q['end'][4:] if span else '-12'))
    import calendar
    mentioned=[i for i in range(1,13) if re.search(r'\b('+calendar.month_name[i].lower()+'|'+calendar.month_abbr[i].lower()+r')\b',text)]
    if mentioned and len(years)==1:
        year=min(years)
        q.update(start=f'{year}-{min(mentioned):02}',end=f'{year}-{max(mentioned):02}')
    if follow and not years and not airports and last.get('archive') and last.get('filters'):
        for key in ('route','start','end','handler','cause','status'):
            if key in last['filters']:q.setdefault(key,last['filters'][key])
    for state in pf.STATES:
        if historic and re.search(r'\b'+state.lower()+r'\b',text):q['status']=state
    if 'all routes' in text:
        for k in ['route','station','destination']:q.pop(k,None)
    for name in pf.CAUSES:
        if name.lower() in text:q['cause']=name
    for name in pf.HANDLERS:
        if name.lower() in text:q['handler']=name
    ids=[i for i,pattern in enumerate(chat.RULES,1) if re.search(pattern,text) or f'bg-{i:02d}' in text]
    if tag or flight:ids=[8,10,1,2,3,4,6,7,12]
    if follow and not tag and last.get('tag') and not years and not airports:
        tag=re.search(r'\d{10}',last['tag'])
        if tag and historic:q={'tag':tag[0]}
    if not ids and follow:ids=last.get('ids',[])
    domain=bool(ids or airports or years or re.search(r'baggage|bag(s)?\b|luggage|incident|summary|recover|route|trend|flight|airline|airport',text))
    if available and domain and not historic and not (tag or flight):
        from agents import REGISTER
        for provider in available:
            try:
                raw=chat.synthesize({'question':text,'controls':[r['title'] for r in REGISTER]},provider,
                    'Select relevant 1-based report numbers. Return a JSON array of integers only.')
                picked=json.loads(raw.strip())
                if isinstance(picked,list):
                    ids=list(dict.fromkeys(ids+[i for i in picked if type(i)==int and 1<=i<=14]))
                    break
            except Exception:continue
    return dict(origins=origins,archive=historic,tag=tag[0] if tag else None,filters=q,ids=ids or [8,10,12,14],domain=domain)

def history_tool(name,q):
    where,args=pf.filters(q)
    extra,bind=pf.incidents(q)
    if name=='Recovery':
        if q.get('tag'):return pf.detail(q['tag'])
        return sorted(pf.export(q),key=lambda r:-r['balance'])[:5]
    if name=='Performance':
        d=pf.dashboard(q)
        return {k:d[k] for k in ['totals','months','routes','comparison']}
    with pf.db() as con:
        return pf.rows(con.execute('SELECT cause,count(*) n,sum(cost) cost'+pf.BASE+where+extra+' GROUP BY cause ORDER BY n DESC',args+bind))

def run(req,query,emit):
    start=time.monotonic()
    def event(name,state):
        emit(dict(agent=name,state=state,ms=round((time.monotonic()-start)*1000)))
    event('Relay','Planning')
    available=providers(req.get('provider'))
    config=plan(req,available)
    if not config['domain']:
        return dict(answer='I can investigate airline baggage. Try a bag tag, a route or a question about transfer risk.',provider='local',reports=[],scope='Relay',agents=[])
    archive=config['archive']
    q=config['filters']
    ids=config['ids']
    reports=[]
    if archive:
        names=['Performance','Cause analysis','Recovery']
        scope='History · '+ ' / '.join(str(q[k]) for k in ('start','end','station','destination','route','handler','cause','kind','status','tag') if q.get(k) and q[k]!='All')
        if scope.endswith(' · '):scope+='2025–26'
        def execute(name):return history_tool(name,q)
    else:
        station=q.get('station',req.get('station','All'))
        dest=q.get('destination',req.get('destination','All'))
        data=json.loads(query(station,req.get('cancel',''),False,dest))
        scope='Operations · '+station+' / '+dest+(' · simulation' if req.get('cancel') else '')
        names=list(dict.fromkeys(data['reports'][i-1]['agent'] for i in ids))
        def execute(name):
            selected=[i for i in ids if data['reports'][i-1]['agent']==name]
            req2=dict(req)
            if config.get('tag') and config['tag'] not in req['question']:req2['question']+=' '+config['tag']
            return chat.answer(req2,data,scope,local=True,only=selected)
    pieces={}
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks={}
        for name in names:
            event(name,'Dispatched')
            tasks[pool.submit(execute,name)]=name
        for f in as_completed(tasks):
            name=tasks[f]
            pieces[name]=f.result()
            event(name,'Complete')
    event('Relay','Validating')
    visual={}
    if archive:
        p=pieces['Performance']
        totals=p['totals']
        causes=pieces['Cause analysis']
        if sum(c['n'] for c in causes)!=totals['issues']:raise ValueError('Refresh after the concurrent change.')
        top=sorted(p['routes'],key=lambda r:-r['rate'])
        years=Counter()
        for m in p['months']:years[m['label'][:4]]+=m['issues']
        answer=f"{totals['issues']:,} incidents across {totals['bags']:,} bags. Gross cost was ${totals['cost']:,}, with ${totals['cost']-totals['recovered']:,} outstanding."
        if len(years)>1:answer+='\n'+' · '.join(f'{k} — {v:,} incidents' for k,v in years.items())
        if len(config['origins'])>1:
            for station in config['origins']:
                subset=[r for r in p['routes'] if r['label'].startswith(station)]
                count=sum(r['issues'] for r in subset)
                bags=sum(r['bags'] for r in subset)
                if bags:answer+=f"\n{station} ? {count:,} incidents / {bags:,} bags ({1000*count/bags:.2f} per 1,000)."
        if p.get('comparison'):
            prior=p['comparison']
            answer+=f"\nSame months in 2025: {prior['issues']} incidents ({prior['rate']} per 1,000 bags)."
        if causes:answer+=f"\nLeading cause — {causes[0]['cause']} ({causes[0]['n']} incidents)."
        if top:answer+=f"\nHighest rate — {top[0]['label']} at {top[0]['rate']} incidents per 1,000 bags."
        visual=dict(months=p['months'],causes=causes,routes=top[:5])
        if causes and not q.get('tag'):
            actions={'Partner handoff':'Reconcile BSM and BTM receipts with the partner before the next transfer.',
            'Short connection':'Prioritize low-margin transfers and review connection cutoffs.',
            'Payload limit':'Review forecast payload with load control before dispatch.',
            'Missed scan':'Audit scan devices and verify the last recorded handling point.',
            'Screening hold':'Request a status update from screening before routing.',
            'Flight disruption':'Review rebooking and rerouting for disrupted transfers.'}
            answer+='\nSuggested action: '+actions[causes[0]['cause']]
        if q.get('tag'):
            row=pieces['Recovery']
            visual={'case':row}
            answer=f"{row['tag']} · {row['flight']} · {row['route']} on {row['day']}\n{row['kind'] or 'No incident'} · {row['cause'] or 'No recorded cause'} · {row['status'] or 'Clear'}\nConnection {row['gap']} min against {row['minimum']} min required. Balance ${row['balance'] or 0}."
    else:
        lines=[pieces[n]['answer'] for n in names if not pieces[n]['answer'].startswith('No open bag')]
        answer='\n\n'.join(lines) or 'No matching open transfer in this selection.'
        reports=[r for n in names for r in pieces[n]['reports']]
        match=re.search(r'\b\d{10}\b',req['question'])
        if match and match[0] in data['timeline']:visual={'timeline':data['timeline'][match[0]]['events']}
    provider='local'
    if available:
        event('Relay','Writing brief')
        for model in available:
            try:
                result=chat.synthesize(dict(question=req['question'],history=req.get('history',[])[-6:],scope=scope,findings=pieces,summary=answer),model)
                if result.strip():answer=result;provider=model;break
            except Exception:continue
    event('Relay','Complete')
    return dict(provider=provider,answer=answer,scope=scope,reports=reports,agents=names,visual=visual,previous=config,
                warning='Using local evidence. Selected model unavailable.' if provider=='local' and req.get('provider',chat.PROVIDER)!='local' else '')
