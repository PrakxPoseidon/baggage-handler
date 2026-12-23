"""Local passenger inbox and tracing desk. External delivery requires an explicit bridge run."""
import json,sqlite3
from contextlib import contextmanager,closing
from seed import ROOT

DB=ROOT/'data'/'saudia-workflow.sqlite3'

@contextmanager
def connection():
    DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB,timeout=10)) as con,con:
        con.row_factory=sqlite3.Row
        con.executescript("""
        CREATE TABLE IF NOT EXISTS inbox(tag TEXT PRIMARY KEY,recipient TEXT,message TEXT,created TEXT,choice TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS trace(tag TEXT PRIMARY KEY,reference TEXT UNIQUE,opened TEXT,match_status TEXT,location TEXT,
            evidence TEXT,report_ids TEXT,state TEXT DEFAULT 'Open',owner TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY,tag TEXT,at TEXT DEFAULT CURRENT_TIMESTAMP,event TEXT,actor TEXT);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY,kind TEXT,tag TEXT,body TEXT,attempts INTEGER DEFAULT 0,sent TEXT);
        """)
        con.execute('BEGIN IMMEDIATE')
        yield con

def record(db,tag,kind,actor,payload):
    db.execute('INSERT INTO log(tag,event,actor) VALUES(?,?,?)',(tag,kind,actor))
    db.execute('INSERT INTO outbox(kind,tag,body) VALUES(?,?,?)',(kind,tag,json.dumps(payload)))

def sync(result):
    with connection() as db:
        for alert in result['reports'][8]['rows']:
            tag=alert['Tag']
            inserted=db.execute('INSERT OR IGNORE INTO inbox(tag,recipient,message,created) VALUES(?,?,?,?)',
                (tag,alert['Recipient'],alert['Message'],result['asof'])).rowcount
            if inserted:record(db,tag,'Alert','Relay',dict(tag=tag,message=alert['Message'],contact=alert['Recipient']))
            alert['Status']='Local inbox'
            alert['Choice']=db.execute('SELECT choice FROM inbox WHERE tag=?',(tag,)).fetchone()[0] or 'Awaiting response'
        for case in result['reports'][11]['rows']:
            tag=case['Tag']
            match=(case['Status'],case['Location'],case['Evidence'],case['Reports'])
            old=db.execute('SELECT * FROM trace WHERE tag=?',(tag,)).fetchone()
            if not old:
                db.execute('INSERT INTO trace(tag,reference,opened,match_status,location,evidence,report_ids) VALUES(?,?,?,?,?,?,?)',
                    (tag,case['Case'],result['asof'],*match))
                record(db,tag,'Trace opened','Relay',case)
            elif tuple(old)[3:7]!=match and old['state']!='Returned':
                db.execute("UPDATE trace SET match_status=?,location=?,evidence=?,report_ids=?,state='Open' WHERE tag=?",(*match,tag))
                record(db,tag,'Match updated','Relay',case)
            case['Workflow']=db.execute('SELECT state FROM trace WHERE tag=?',(tag,)).fetchone()[0]

def view(tag):
    with connection() as db:
        def one(table):
            row=db.execute('SELECT * FROM '+table+' WHERE tag=?',(tag,)).fetchone()
            return dict(row) if row else None
        return dict(alert=one('inbox'),trace=one('trace'),history=[dict(x) for x in db.execute('SELECT * FROM log WHERE tag=? ORDER BY id',(tag,))])

def update(p):
    tag=p['tag'];action=p['action']
    with connection() as db:
        if action in ('Delivery','Airport pickup'):
            row=db.execute('SELECT choice FROM inbox WHERE tag=?',(tag,)).fetchone()
            if not row:raise ValueError('No active alert')
            if row[0]!=action:
                db.execute('UPDATE inbox SET choice=? WHERE tag=?',(action,tag))
                record(db,tag,action,'Passenger demo',dict(tag=tag,choice=action))
        else:
            actor=p.get('actor','').strip()
            if not 1<=len(actor)<=48:raise ValueError('Enter a reviewer name.')
            row=db.execute('SELECT * FROM trace WHERE tag=?',(tag,)).fetchone()
            if not row or p.get('state')!=row['state']:raise ValueError('Reopen this case before continuing.')
            if action=='Verify' and row['state']=='Open' and row['match_status'] in ('Matched','Candidate'):
                state='Verified'
            elif action=='Escalate' and row['state']=='Open':state='Escalated'
            elif action=='Return' and row['state']=='Verified':state='Returned'
            else:raise ValueError('Review the evidence before advancing the case.')
            db.execute('UPDATE trace SET state=?,owner=? WHERE tag=?',(state,actor,tag))
            record(db,tag,state,actor,dict(tag=tag,reference=row['reference'],status=state))
    return view(tag)

