"""Run python warehouse.py once per new demo schema."""
import os, re
from seed import MODEL, generate, ROOT
from datetime import datetime
from contextlib import contextmanager

@contextmanager
def session():
    from databricks import sql
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env',interpolate=False)
    required=['SERVER_HOSTNAME','HTTP_PATH','TOKEN','CATALOG','SCHEMA']
    missing=[k for k in required if not os.getenv('DATABRICKS_'+k)]
    if missing:raise RuntimeError('Missing Databricks settings in .env: '+', '.join(missing))
    catalog, schema = (os.environ['DATABRICKS_'+k] for k in ('CATALOG','SCHEMA'))
    if not all(re.fullmatch('[A-Za-z_][A-Za-z_0-9-]*',s) for s in (catalog,schema)):
        raise ValueError('Use simple catalog and schema names')
    with sql.connect(server_hostname=os.environ['DATABRICKS_SERVER_HOSTNAME'],
                     http_path=os.environ['DATABRICKS_HTTP_PATH'],
                     access_token=os.environ['DATABRICKS_TOKEN']) as db, db.cursor() as cur:
        cur.execute("SET TIME ZONE 'UTC'")
        yield cur, f"`{catalog}`.`{schema}`"

def literal(x):
    # Only generated values, never request inputs
    if isinstance(x,datetime):return "TIMESTAMP '"+x.strftime('%Y-%m-%d %H:%M:%S')+"'"
    if isinstance(x,str):
        if "'" in x or chr(92) in x:raise ValueError(x)
        return "'"+x+"'"
    return str(x).upper()

def populate(cur,path,delta=True):
    cur.execute('CREATE SCHEMA '+path)
    for name,rows in generate().items():
        table=path+'.'+name
        ddl=', '.join(f"`{k}` {v}" for k,v in MODEL[name].items())
        cur.execute(f'CREATE TABLE {table} ({ddl})'+(' USING DELTA' if delta else ''))
        for i in range(0,len(rows),400):
            values=','.join('('+','.join(map(literal,r.values()))+')' for r in rows[i:i+400])
            cur.execute(f'INSERT INTO {table} VALUES '+values)
        cur.execute('SELECT COUNT(*) FROM '+table)
        if cur.fetchone()[0]!=len(rows):raise RuntimeError(name)
        print(name,len(rows))

def fetch(cur,path):
    data={}
    for name,cols in MODEL.items():
        fields=','.join(f"`{k}`" for k in cols)
        cur.execute(f'SELECT {fields} FROM {path}.{name} ORDER BY 1')
        data[name]=[dict(zip(cols,r)) for r in cur.fetchall()]
    return data

def read():
    with session() as (cur,path):
        return fetch(cur,path)

def verify(data):
    from agents import orchestrate
    from decimal import Decimal
    expected=generate()
    for name,rows in expected.items():
        pk=next(iter(MODEL[name]))
        def canonical(records):
            return [tuple(Decimal(str(r[k])) if t.startswith('DECIMAL') else r[k]
                          for k,t in MODEL[name].items())
                    for r in sorted(records,key=lambda r:r[pk])]
        if canonical(rows)!=canonical(data[name]):
            raise ValueError(f'{name} differs from the deterministic seed')
    reports=orchestrate(data)['reports']
    if len(reports)!=14 or not all(r['rows'] for r in reports):
        raise ValueError('Incomplete report coverage')
    print('Verified',sum(map(len,data.values())),'rows and 14 reports')

def load():
    with session() as (cur,path):
        populate(cur,path)
        verify(fetch(cur,path))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify', action='store_true')
    if parser.parse_args().verify:verify(read())
    else:load()
