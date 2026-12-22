"""Opt-in outbound event adapter for approved messaging and tracing middleware."""
import json,os,urllib.request
from urllib.parse import urlsplit
import storage,workflow

class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def deliver(kind,send=False,limit=25):
    if kind not in ('alerts','tracing') or not 1<=limit<=500:raise ValueError('Invalid queue or batch size')
    group="kind IN ('Alert','Delivery','Airport pickup')"
    if kind=='tracing':group='NOT '+group
    with workflow.connection() as db:
        items=db.execute('SELECT * FROM outbox WHERE sent IS NULL AND '+group+' ORDER BY id LIMIT ?',(limit,)).fetchall()
    if not send:return len(items)
    url=os.environ['RELAY_'+kind.upper()+'_URL']
    token=os.environ['RELAY_'+kind.upper()+'_TOKEN']
    if not url.startswith('https://') or not urlsplit(url).hostname or not token:
        raise ValueError('Configure HTTPS middleware and its access token first.')
    client=urllib.request.build_opener(Direct)
    for item in items:
        key=f"relay-{kind}-{item['id']}-{item['tag']}"
        data=json.dumps({'id':key,'event':item['kind'],'payload':json.loads(item['body'])}).encode()
        req=urllib.request.Request(url,data=data,headers={'Content-Type':'application/json',
            'Authorization':'Bearer '+token,'Idempotency-Key':key})
        with workflow.connection() as db:
            db.execute('UPDATE outbox SET attempts=attempts+1 WHERE id=?',(item['id'],))
        with client.open(req,timeout=10) as response:
            if not 200<=response.status<300:raise RuntimeError('Delivery rejected')
        with workflow.connection() as db:
            db.execute('UPDATE outbox SET sent=CURRENT_TIMESTAMP WHERE id=?',(item['id'],))
    return len(items)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('queue',choices=['alerts','tracing'])
    p.add_argument('--send',action='store_true')
    p.add_argument('--limit',type=int,default=25)
    args=p.parse_args()
    print('Acknowledged' if args.send else 'Pending in batch',deliver(args.queue,args.send,args.limit))
