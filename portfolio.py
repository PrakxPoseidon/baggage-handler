"""Historical baggage cohort and a separate, local approval ledger."""
import sqlite3, threading, calendar, random
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from seed import ROOT,STATIONS

FILE=ROOT/'data'/'saudia-portfolio.sqlite3'
LOCK=threading.Lock()
ROUTES=[s+'-'+d for s in STATIONS for d in ('FRA','LHR','SIN')]
CAUSES=['Short connection','Missed scan','Payload limit','Flight disruption','Partner handoff','Screening hold']
HANDLERS=['AeroLink','SkyPort','Ramp One']
STATES=['Open','Assigned','Approved','Partial','Resolved']
MONTHS=[f'{y}-{m:02}' for y in (2025,2026) for m in range(1,13)]
SCHEMA="""
CREATE TABLE journey(tag TEXT PRIMARY KEY,day TEXT,route TEXT,flight TEXT,handler TEXT,
    gap INT,minimum INT,cause TEXT,kind TEXT,cost INTEGER);
CREATE INDEX by_date ON journey(day,route);
CREATE INDEX incident_date ON journey(day,route) WHERE cause IS NOT NULL;
CREATE TABLE claim(tag TEXT PRIMARY KEY REFERENCES journey(tag),status TEXT,owner TEXT,approved_by TEXT,recovered INT);
CREATE TABLE audit(id INTEGER PRIMARY KEY,tag TEXT REFERENCES claim(tag),at TEXT,actor TEXT,event TEXT,amount INT,note TEXT);
CREATE INDEX by_tag ON audit(tag);
"""

def seed(path):
    rng=random.Random(811)
    conn=sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        trips=[]; claims=[]; events=[]
        for n,mo in enumerate(MONTHS):
            y,m=map(int,mo.split('-'))
            days=calendar.monthrange(y,m)[1]
            for i in range(5000):
                r=rng.choices(range(12),[8,12,9,7,10,9,5,6,12,7,11,8])[0]
                route=ROUTES[r]
                day=f'{mo}-{rng.randint(1,days):02}'
                minimum=90 if route.startswith('JED') else 45
                gap=minimum+rng.randint(-12,85)
                handler=rng.choice(HANDLERS)
                tag=str(8040000000+n*5000+i)
                prob=.007+(.009 if m in (6,7,12) else 0)+.004*(handler=='Ramp One')+.018*(gap<minimum)+.005*(r>=9)
                surge=(n>=20 and route=='JED-LHR')
                if surge:prob+=.047
                cost=0;cause=kind=None
                if rng.random()<prob:
                    cause=rng.choices(CAUSES,[24 if gap<minimum+10 else 0,19,8,14,58 if surge else 10,8])[0]
                    kind=rng.choices(['Late','Lost','Damage','Pilferage'],[76,6,15,3])[0]
                    cost=rng.randint(55,390)+(600 if kind=='Lost' else 0)
                    status=rng.choices(STATES,[14,8,10,13,55] if n<18 else [35,20,10,10,25])[0]
                    stage=STATES.index(status)
                    owner=rng.choice(['Priya','Sam','Imran']) if stage else ''
                    approver='Alex' if stage>=2 else ''
                    paid=cost if stage==4 else cost//2 if stage==3 else 0
                    claims.append((tag,status,owner,approver,paid))
                    for step in range(stage+1):
                        if step==3 and stage==4:continue
                        ts=(datetime.fromisoformat(day)+timedelta(hours=14+step)).isoformat()+'Z'
                        events.append((tag,ts,['Relay',owner,approver,owner,owner][step],STATES[step],paid if step>=3 else 0,'Synthetic history'))
                trips.append((tag,day,route,'RY'+str(500+r),handler,gap,minimum,cause,kind,cost))
        conn.executemany('INSERT INTO journey VALUES(?,?,?,?,?,?,?,?,?,?)',trips)
        conn.executemany('INSERT INTO claim VALUES(?,?,?,?,?)',claims)
        conn.executemany('INSERT INTO audit(tag,at,actor,event,amount,note) VALUES(?,?,?,?,?,?)',events)
        conn.commit()
    finally:conn.close()

def ensure():
    with LOCK:
        if not FILE.exists():
            FILE.parent.mkdir(exist_ok=True)
            import tempfile
            with tempfile.TemporaryDirectory(dir=FILE.parent) as d:
                temp=Path(d)/'new.db'
                seed(temp)
                temp.replace(FILE)

@contextmanager
def db(write=False):
    ensure()
    con=sqlite3.connect(FILE,timeout=10)
    con.row_factory=sqlite3.Row
    try:
        con.execute('PRAGMA foreign_keys=ON')
        if not write:con.execute('PRAGMA query_only=ON')
        con.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield con
        con.commit()
    finally:con.close()

def filters(q):
    start=q.get('start') or MONTHS[0]
    end=q.get('end') or MONTHS[-1]
    if start not in MONTHS or end not in MONTHS or start>end:raise ValueError('Choose a valid month range.')
    where=' WHERE day>=? AND day<=?'
    params=[start+'-01',end+'-31']
    for key,col,options in [('station','substr(route,1,3)',STATIONS),('destination','substr(route,5,3)',['LHR','FRA','SIN']),('route','route',ROUTES),('handler','handler',HANDLERS)]:
        if q.get(key) not in (None,'','All'):
            if q[key] not in options:raise ValueError('Unknown scope')
            where+=' AND '+col+'=?'
            params.append(q[key])
    return where,params

def incidents(q):
    where=' AND cause IS NOT NULL'
    args=[]
    for k,options in [('cause',CAUSES),('status',STATES),('kind',['Lost','Damage','Late','Pilferage'])]:
        if q.get(k):
            if q[k] not in options:raise ValueError('Unknown case filter')
            where+=' AND '+k+'=?'
            args.append(q[k])
    if q.get('tag'):
        where+=' AND j.tag=?'
        args.append(q['tag'])
    return where,args

BASE=' FROM journey j LEFT JOIN claim c USING(tag)'
FIELDS='j.tag,day,route,flight,handler,cause,kind,cost,status,owner,recovered,cost-recovered AS balance'
def rows(cur):return [dict(r) for r in cur]
def dashboard(q):
    where,args=filters(q)
    extra,bind=incidents(q)
    period=BASE+where
    scoped=period+extra
    with db() as conn:
        def run(sql,sc=True):
            return rows(conn.execute(sql,args+bind if sc else args))
        def group(expr):
            buckets={r['label']:dict(r,issues=0,cost=0,recovered=0,unresolved=0) for r in run(
                'SELECT '+expr+' label,count(*) bags FROM journey j'+where+' GROUP BY 1 ORDER BY 1',False)}
            for r in run('SELECT '+expr+' label,count(*) issues,sum(cost) cost,sum(recovered) recovered,sum(status!="Resolved") unresolved'+scoped+' GROUP BY 1'):
                buckets[r['label']].update(r)
            for r in buckets.values():r['rate']=round(1000*r['issues']/r['bags'],2)
            return list(buckets.values())
        months=group('substr(day,1,7)')
        routes=group('route')
        totals={k:sum(r[k] for r in months) for k in ['bags','issues','cost','recovered','unresolved']}
        totals['rate']=round(1000*totals['issues']/totals['bags'],2) if totals['bags'] else None
        flow=run('SELECT cause,kind,status,count(*) n,sum(cost) cost'+scoped+' GROUP BY 1,2,3 ORDER BY 4 DESC')
        cases=run('SELECT '+FIELDS+scoped+' ORDER BY balance DESC,day DESC,j.tag LIMIT 100')
        check=run('SELECT count(*) n,coalesce(sum(cost-recovered),0) balance'+scoped)[0]
        if check['n']!=totals['issues'] or check['balance']!=totals['cost']-totals['recovered']:raise ValueError('Reconciliation failed')
        comparison=None
        start=q.get('start') or MONTHS[0]
        end=q.get('end') or MONTHS[-1]
        if start.startswith('2026'):
            prev={**q,'start':'2025'+start[4:],'end':'2025'+end[4:]}
            prior,pa=filters(prev)
            base=conn.execute('SELECT count(*) FROM journey j'+prior,pa).fetchone()[0]
            count=conn.execute('SELECT count(*)'+BASE+prior+extra,pa+bind).fetchone()[0]
            comparison=dict(bags=base,issues=count,rate=round(1000*count/base,2) if base else None)
        return dict(totals=totals,months=months,routes=routes,flow=flow,cases=cases,comparison=comparison)

def export(q):
    w,a=filters(q)
    x,b=incidents(q)
    with db() as con:return rows(con.execute('SELECT '+FIELDS+BASE+w+x+' ORDER BY day DESC',a+b))

def detail(tag):
    with db() as con:
        r=con.execute('SELECT '+FIELDS+',gap,minimum,approved_by'+BASE+' WHERE j.tag=?',(tag,)).fetchone()
        if not r:raise ValueError('Unknown bag')
        return dict(r,events=rows(con.execute('SELECT * FROM audit WHERE tag=? ORDER BY id',(tag,))))

def change(p):
    tag=p['tag']
    actor=p['actor'].strip()
    note=p.get('note','').strip()
    action=p['action']
    if not 1<=len(actor)<=48 or len(note)>360:raise ValueError('Enter a reviewer and a short note.')
    with db(True) as con:
        row=con.execute('SELECT status,owner,approved_by,recovered,cost'+BASE+' WHERE j.tag=? AND cause IS NOT NULL',(tag,)).fetchone()
        if not row:raise ValueError('Unknown case')
        state,owner,reviewer,paid,cost=row
        if (state,paid)!=(p.get('status'),p.get('recovered')):raise ValueError('Case changed. Reopen it before continuing.')
        amount=0
        if action=='Assign' and state=='Open':
            state='Assigned';owner=actor
        elif action=='Approve' and state=='Assigned':
            if actor.casefold()==owner.casefold():raise ValueError('Use a different reviewer for approval.')
            state='Approved';reviewer=actor
        elif action=='Recover' and state in ('Approved','Partial'):
            amount=p['amount']
            if type(amount)!=int or not 0<amount<=cost-paid:raise ValueError('Enter a whole dollar amount within the balance.')
            paid+=amount
            state='Resolved' if cost==paid else 'Partial'
        else:raise ValueError('Invalid transition')
        con.execute('UPDATE claim SET status=?,owner=?,approved_by=?,recovered=? WHERE tag=?',(state,owner,reviewer,paid,tag))
        con.execute('INSERT INTO audit(tag,at,actor,event,amount,note) VALUES(?,?,?,?,?,?)',
                    (tag,datetime.now(timezone.utc).isoformat(),actor,state,amount,note))
    return detail(tag)
