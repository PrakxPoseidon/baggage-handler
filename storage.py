"""Local SQLite storage with read-only queries and explicit initialization."""
from contextlib import closing
from datetime import datetime
import os
import sqlite3
from seed import ROOT,MODEL,generate

DB=ROOT/'data'/'saudia-operations.sqlite3'
if (ROOT/'.env').exists():
    for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
        key,sep,value=line.partition('=')
        if sep and key.strip() and not key.lstrip().startswith('#'):
            os.environ.setdefault(key.strip(),value.strip().strip(chr(34)+chr(39)))
MODE=os.getenv('RELAY_SOURCE','sqlite').strip().lower()
if MODE not in ('sqlite','databricks'):
    raise ValueError('RELAY_SOURCE must be sqlite or databricks')

REFERENCES={
    'flight_leg_id':'flight_leg(flight_leg_id)',
    'baggage_item_id':'baggage_item(baggage_item_id)',
    'ground_handler_id':'ground_handler(ground_handler_id)',
    'bag_tag_number':'baggage_item(bag_tag_number)'
}
UNIQUE={('baggage_item','bag_tag_number'),('weight_balance','flight_leg_id'),
        ('baggage_irregularity','baggage_item_id')}

def create(path=DB):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb'):
        pass
    data=generate()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN')
        for table,cols in MODEL.items():
            fields=[]
            for i,(col,kind) in enumerate(cols.items()):
                affinity={'STRING':'TEXT','TIMESTAMP':'TEXT','BOOLEAN':'INTEGER',
                          'BIGINT':'INTEGER','INT':'INTEGER'}.get(kind,'NUMERIC')
                clause=f'{col} {affinity} NOT NULL'
                if i==0:clause+=' PRIMARY KEY'
                if (table,col) in UNIQUE:clause+=' UNIQUE'
                if not (table=='found_report' and col=='bag_tag_number') and col in REFERENCES and not REFERENCES[col].startswith(table+'('):
                    clause+=' REFERENCES '+REFERENCES[col]
                if kind=='BOOLEAN':clause+=f' CHECK ({col} IN (0,1))'
                fields.append(clause)
            db.execute(f"CREATE TABLE {table} ({','.join(fields)})")
            values=[tuple(str(x) if isinstance(x,datetime) else x for x in row.values()) for row in data[table]]
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in cols)})",values)
        db.execute('CREATE INDEX scan_chain ON baggage_scan(baggage_item_id,scan_timestamp)')
        db.execute('CREATE INDEX partner_lookup ON partner_message(baggage_item_id)')
        if db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Invalid foreign keys')
    print('Created',path)

def local_read(path=DB):
    if path==DB and not path.exists():create(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        result={}
        convert={'TIMESTAMP':datetime.fromisoformat,'BOOLEAN':bool}
        for table,cols in MODEL.items():
            rows=db.execute(f"SELECT {','.join(cols)} FROM {table} ORDER BY 1")
            result[table]=[{k:convert[t](v) if t in convert else v for (k,t),v in zip(cols.items(),row)}
                           for row in rows]
        return result

def read():
    if MODE=='databricks':
        import warehouse
        return warehouse.read()
    if not DB.exists():create()
    return local_read()

if __name__=='__main__':
    import warehouse
    if not DB.exists():create()
    data=local_read()
    for name,rows in data.items():print(name,len(rows))
    warehouse.verify(data)
