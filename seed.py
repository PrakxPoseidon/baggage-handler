"""Synthetic transfer cohort. All times UTC, currency USD."""
from datetime import datetime, timedelta
from random import Random
from pathlib import Path
import json
import math

# Timing and sigmoid adapted from Airport Digital Twin, see TWIN-LICENSE.txt
def timing(rng, median, sigma):
    return max(1,round(rng.lognormvariate(math.log(median),sigma)))

def miss_probability(margin):
    return 1/(1+math.exp(.15*(margin+35)))


ROOT = Path(__file__).resolve().parent
MODEL = json.loads((ROOT/'model.json').read_text())
MODEL.pop('_notice')
NOW = datetime(2026, 12, 20, 12)
STATIONS = ['RUH','DMM','MED','JED']

def generate():
    rng = Random(71)
    events = Random(123)
    extra = Random(522)
    data = {t: [] for t in MODEL}
    def add(table,*args):
        data[table].append(dict(zip(MODEL[table],args,strict=True)))
    for i,name in enumerate(['AeroLink','SkyPort','Ramp One'],1):
        add('ground_handler',i,name)
    for leg in range(1,121):
        active = leg>96
        station = STATIONS[(leg-1)%4]
        dest = rng.choice(['LHR','SIN','FRA'])
        now = NOW if active else NOW-timedelta(days=1+(96-leg)//4)
        status = rng.choices(['Scheduled','Delayed','Cancelled'],[72,23,5])[0]
        if leg==98: status='Cancelled'
        gate = rng.random()<.16
        swap = rng.random()<.18
        depart = now+timedelta(minutes=rng.randint(10,85))
        add('flight_leg',leg,'RY'+str(300+leg),station,dest,status,depart,depart+timedelta(minutes=20 if status=='Delayed' else 0))
        cargo = rng.randint(900,4300)
        limit = 72000 if swap else 76000
        add('weight_balance',leg,leg,'A320' if swap else 'A321',limit,42000,12000,9500,cargo,2400,rng.randint(110,155))
        for j in range(12):
            b=(leg-1)*12+j+1
            tag=str(7120000000+b)
            handler=rng.randint(1,3)
            partner=rng.choice(['AX','QZ','Direct','Direct'])
            complete=partner=='Direct' or rng.random()>.23
            hold=rng.random()<.09
            age=rng.randint(12,56)
            start=now-timedelta(minutes=age)
            mct=90 if station=='JED' else 45
            missing=rng.random()<.17
            stale=rng.random()<.16
            point='Transfer' if not missing else 'Induction'
            pax=b-1 if j==11 else b
            if j!=11:add('transfer_manifest',pax,leg,pax,2 if j==10 else 1)
            profile=(extra.choice(['Black','Blue','Red','Grey']),extra.choice(['Hard','Soft','Duffel']),extra.choice(['Metro','Wave','Vista']))
            add('baggage_item',b,leg,pax,tag,'Open' if active else 'Closed','Hold' if hold else 'Clear',start,partner!='Direct')
            add('transfer_context',b,handler,partner,gate,swap,now,'P'+str(b)+'@example.invalid','Day' if j<6 else 'Night',mct,
                now-timedelta(minutes=7),now-timedelta(minutes=9),start+timedelta(minutes=5),*profile)
            if partner!='Direct':
                add('partner_message',2*b-1,b,'BSM',start)
                if complete:add('partner_message',2*b,b,'BTM',start+timedelta(minutes=8 if b%13==0 else 1))
            seq=0
            def scan(point,when,result='OK',airport=station):
                nonlocal seq
                seq+=1
                add('baggage_scan',10*b+seq,b,point,when,mct,seq,result,airport+'-'+point[:3].upper()+'-'+str(1+j%4),handler if airport==station else handler%3+1,'Clear')
            scan('Drop',start)
            screening=min(age-5,timing(events,5,.35))
            data['transfer_context'][-1]['screening_update_at']=start+timedelta(minutes=screening)
            sorting=max(screening+1,timing(events,15,.30))
            if not stale:
                if screening<=age:
                    scan('Screening',start+timedelta(minutes=screening),'Hold' if hold else 'OK')
                if not hold:
                    if sorting<age-4:scan('Sorted',start+timedelta(minutes=sorting))
                    scan(point,now-timedelta(minutes=4))
            if active:
                if j==0 or stale or missing:
                    add('found_report',b,tag if b%3 else '',station,*profile,leg,now-timedelta(minutes=1))
                continue
            etd=data['flight_leg'][-1]['estimated_departure_time']
            margin=(etd-start).total_seconds()/60-mct
            missed=events.random()<miss_probability(margin)
            risks=[(hold,'Screening'),(status=='Cancelled','Disruption'),(not complete,'Interline'),(missing or stale,'Scan gap'),(65900+cargo>=limit-2500,'Payload'),(margin<0,'Connection'),(gate,'Gate change')]
            causes=[c for flag,c in risks if flag]
            kind=None
            if missed or status=='Cancelled' or rng.random()<.025+.14*len(causes)+.05*(handler==3):
                cause='Disruption' if status=='Cancelled' else 'Connection' if missed else rng.choice(causes) if causes else 'Handling'
                kind='Late' if missed or status=='Cancelled' else rng.choice(['Late','Late','Lost','Damage','Pilferage'])
                add('baggage_irregularity',b,b,kind,cause,rng.randint(40,400),'USD','WT'+str(b))
                add('expense_claim',b,extra.randint(15,95) if kind=='Late' else 0,b%7!=0,True,b%89==0,1.35)
                add('delivery',b,rng.randint(15,80) if kind=='Late' else 0)
            if kind=='Lost':continue
            if hold:scan('Released',now+timedelta(minutes=1))
            actual=etd+timedelta(hours=3 if kind=='Late' else 0)
            if kind=='Late':scan('Rebooked',etd)
            loaded=min(actual-timedelta(minutes=1),max(now+timedelta(minutes=2),start+timedelta(minutes=timing(events,35,.30))))
            if kind=='Late':loaded=actual-timedelta(minutes=15)
            scan('Loaded',loaded)
            arrival=actual+timedelta(hours=5)
            minute=0
            for point,median,sigma in [('Unloaded',10,.30),('Carousel',25,.25),('Claimed',40,.20)]:
                minute=max(minute+1,timing(events,median,sigma))
                scan(point,arrival+timedelta(minutes=minute),airport=dest)
            if kind in ('Damage','Pilferage'):
                chain=data['baggage_scan'][-seq:]
                chosen=extra.choice([k for k,x in enumerate(chain) if x['scan_point_type'] in ('Loaded','Unloaded','Carousel')])
                for record in chain[chosen:]:record['observed_condition']=kind
    return data
