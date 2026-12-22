"""CLI used by VS Code specialists and by any terminal."""
import argparse,json
from agents import orchestrate
from storage import read,MODE
from seed import STATIONS

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('number',type=int,choices=range(1,15))
    p.add_argument('--station',choices=['All',*STATIONS],default='All')
    p.add_argument('--tag')
    p.add_argument('--limit',type=int,default=10)
    args=p.parse_args()
    result=orchestrate(read(),args.station)
    report=result['reports'][args.number-1]
    rows=report.pop('rows')
    if args.tag:
        rows=[r for r in rows if r.get('Tag')==args.tag]
        report['timeline']=result['timeline'].get(args.tag)
    if args.number==6:report['partners']=result['partners']
    for row in rows:row.pop('Recipient',None)
    print(json.dumps(dict(source=MODE,station=args.station,asof=result['asof'],matches=len(rows),
                          sample=rows[:max(0,args.limit)],**report),indent=2))
