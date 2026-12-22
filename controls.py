"""Point-in-time transfer controls and validation. UTC, minutes and USD."""
from collections import Counter,defaultdict
from datetime import timedelta
from decimal import Decimal
from functools import lru_cache
from math import exp

def minutes(delta):
    return int(delta.total_seconds()//60)

def gaps(scans,start,now,departure,hold=False,arrival=None,cancelled=False):
    # Local service targets. A downstream scan also makes earlier stages due.
    valid=[s for s in scans if s['scan_timestamp']<=now and s.get('scan_result_status') in ('OK','Hold')]
    observed={}
    for s in sorted(valid,key=lambda s:s['scan_timestamp']):
        observed.setdefault(s['scan_point_type'],s['scan_timestamp'])
    deadlines=[('Drop',start),('Screening',start+timedelta(minutes=10))]
    if not hold:
        deadlines.extend([('Sorted',start+timedelta(minutes=20)),('Transfer',start+timedelta(minutes=25))])
        if not cancelled:
            deadlines.append(('Loaded',departure))
            if arrival:deadlines.extend([('Unloaded',arrival+timedelta(minutes=25)),('Carousel',arrival+timedelta(minutes=45))])
    missing=[]
    later=None
    for k,due in reversed(deadlines):
        if k not in observed:
            if due<=now or later:missing.append('Missing '+k)
        else:
            if later and observed[k]>later:missing.append('Out of order '+k)
            later=observed[k]
    age=minutes(now-max(observed.values(),default=start))
    if age>=20 and not hold and not any(k in observed for k in ('Loaded','Claimed','Carousel')):
        missing.append(f'No valid scan for {age} min')
    if any(s['scan_timestamp']<=now and s.get('scan_result_status') not in ('OK','Hold') for s in scans):
        missing.append('Failed scan')
    return list(reversed(missing))

def features(b,chain,now):
    start=b['acceptance_timestamp']
    flight_known=now>=b['flight_update_at']
    status=b['flight_status'] if flight_known else 'Scheduled'
    gate=flight_known and b['gate_changed']
    departure=b['estimated_departure_time'] if flight_known else b['scheduled_departure_time']
    margin=minutes(departure-start)-b['minimum_minutes']
    scans=[s for s in chain if s['scan_timestamp']<=now]
    held=now>=b['screening_update_at'] and b['security_screening_status']=='Hold'
    for s in scans:
        if s['scan_result_status']=='Hold':held=True
        if s['scan_point_type']=='Released' and s['scan_result_status']=='OK':held=False
    arrival=b.get('arrival_at',departure+timedelta(hours=5))
    missing=gaps(scans,start,now,departure,held,arrival,status=='Cancelled')
    known=now>=b['load_update_at']
    spare=float(b['max_takeoff_weight_kg']-sum(b[x+'_kg'] for x in
        ('dry_operating_weight','takeoff_fuel','passenger_weight','cargo_weight','baggage_weight')))
    messages={}
    for m in b['messages']:
        if m['received_at']<=now:
            key=m['message_type']
            messages[key]=min(messages.get(key,now),m['received_at'])
    faults=[]
    if b['interline_indicator']:
        for key,delay in [('BSM',0),('BTM',5)]:
            due=start+timedelta(minutes=delay)
            if key not in messages and now>=due:faults.append('Missing '+key)
            elif key in messages and messages[key]>due:faults.append('Late '+key)
    flags={
        1:(margin<10,f'{margin:+} min margin','Prioritize transfer'),
        2:(bool(missing),', '.join(missing),'Locate and rescan'),
        3:(known and (spare<3000 or b['aircraft_changed']),f"{b['aircraft_type_code']} · {spare:,.0f} kg spare"+(' · swap' if b['aircraft_changed'] else ''),'Review load with dispatcher'),
        4:(status!='Scheduled' or gate,status+(' / new gate' if gate else ''),'Reroute' if status=='Cancelled' else 'Confirm gate and timing'),
        6:(bool(faults),b['partner']+' · '+', '.join(faults),'Request partner acknowledgement'),
        7:(held,'Screening hold','Check with screening desk')}
    issues={k:v[1:] for k,v in flags.items() if v[0]}
    x=(1,)+tuple(int(k in issues) for k in flags)+(int(status=='Cancelled'),int(margin<0),int(known),int(now>=b['screening_update_at']))
    return margin,issues,x

def observations(b,scans):
    start=b['acceptance_timestamp']
    clock=b['snapshot_at']
    moments=[(start,'Drop' if any(s['scan_point_type']=='Drop' and s['scan_timestamp']==start for s in scans) else 'Acceptance')]
    moments.extend((s['scan_timestamp'],s['scan_point_type']) for s in scans if start<=s['scan_timestamp']<=clock and not (s['scan_timestamp']==start and s['scan_point_type']=='Drop'))
    return [(t,label,*features(b,scans,t)) for t,label in sorted(moments)]+[(clock,'Snapshot',*features(b,scans,clock))]

@lru_cache(maxsize=4)
def train(rows):
    # Split by flight day before fitting. Each bag has unit total weight.
    days=sorted({r[0] for r in rows})
    if len(days)<2:raise ValueError('Need at least two days of history')
    split=days[max(1,len(days)*4//5)]
    freq=Counter()
    test=[]
    count=0
    for day,points,y in rows:
        if day>=split:test.append((points,y));continue
        count+=1
        for x in points:freq[x,y]+=1/len(points)
    w=[0.0]*len(rows[0][1][0])
    def probability(x):
        return 1/(1+exp(-sum(a*c for a,c in zip(w,x))))
    for _ in range(180):
        grad=[0.0]*len(w)
        for (x,y),weight in freq.items():
            e=(y-probability(x))*weight
            for i,a in enumerate(x):grad[i]+=e*a
        for i,g in enumerate(grad):w[i]+=1.25*g/count
    def measure(pos):
        pairs=[(probability(points[pos]),y) for points,y in test]
        tp=sum(p>=.25 and y for p,y in pairs)
        flagged=sum(p>=.25 for p,_ in pairs)
        actual=sum(y for _,y in pairs)
        return dict(positives=actual,flags=flagged,precision=round(tp/flagged,3) if flagged else None,
            recall=round(tp/actual,3) if actual else None,brier=round(sum((p-y)**2 for p,y in pairs)/len(pairs),4))
    return probability,dict(trained=count,heldOut=len(test),cutoff=str(split),drop=measure(0),snapshot=measure(-1))

def manifest_check(data):
    expected={(r['flight_leg_id'],r['pax_profile_id']):r['checked_bags'] for r in data['transfer_manifest']}
    actual=Counter((b['flight_leg_id'],b['pax_profile_id']) for b in data['baggage_item'])
    if len(expected)!=len(data['transfer_manifest']) or dict(actual)!=expected:raise ValueError('Transfer manifest does not reconcile')
    if len({b['bag_tag_number'] for b in data['baggage_item']})!=len(data['baggage_item']):raise ValueError('Duplicate baggage tag')
    return expected

def costs(closed,expense,delivery):
    entries=[]; passenger=Counter()
    for b,case in closed:
        if not case:continue
        k=b['baggage_item_id']
        ex=expense[k]
        if case['compensation_currency_code']!='USD':raise ValueError('Currency conversion required')
        comp=Decimal(str(case['compensation_amount']))
        interim=Decimal(str(ex['interim_expense_usd']))
        ship=Decimal(str(delivery[k]))
        if min(comp,interim,ship)<0:raise ValueError('Negative expense')
        key=b['flight_leg_id'],b['pax_profile_id']
        passenger[key]+=comp+interim
        entries.append((b,case,ex,key,comp,interim,ship))
    for b,case,ex,key,comp,interim,ship in entries:
        # Reference for review only. Never truncate actual expenses or determine payment.
        fx=Decimal(str(ex['usd_per_sdr']))
        if fx<=0:raise ValueError('Missing SDR conversion')
        review=[]
        if not ex['mc99_applicable'] or ex['special_declaration'] or b['acceptance_timestamp'].date().isoformat()<'2024-12-28':
            review.append('Manual policy review')
        elif passenger[key]>1519*fx:review.append('Above passenger reference')
        if interim and not ex['receipt_verified']:review.append('Verify receipts')
        yield b,case,dict(Bag=b['bag_tag_number'],Compensation=float(comp),Interim=float(interim),Delivery=float(ship),
            USD=float(comp+interim+ship),Review=', '.join(review) or 'No exception')

def attribution(chain,kind):
    previous=None
    for s in chain:
        if s.get('observed_condition')==kind:
            return (previous['scan_point_type'] if previous else 'Unknown',s['scan_point_type'],s['ground_handler_id'],s['scan_device_code'][:3])
        previous=s
    return 'Unknown','Unverified',None,'Unknown'

def match_cases(bags,found):
    exact=defaultdict(list);untagged=defaultdict(list)
    def key(r):return tuple(r[k] for k in ('flight_leg_id','bag_color','bag_style','bag_brand'))
    for r in found:
        if r['bag_tag_number']:exact[r['bag_tag_number']].append(r)
        else:untagged[key(r)].append(r)
    profiles=Counter(key(b) for b in bags)
    for b in bags:
        tag=b['bag_tag_number']
        valid=lambda r:b['acceptance_timestamp']<=r['found_at']<=b['snapshot_at']
        matches=[r for r in exact[tag] if valid(r)]
        status='Investigating';method='No match'
        if matches:
            status='Matched' if len(matches)==1 and key(matches[0])==key(b) else 'Review'
            method='Tag + profile' if status=='Matched' else 'Conflicting reports'
        else:
            matches=[r for r in untagged[key(b)] if valid(r)]
            if matches:
                status='Candidate' if len(matches)==profiles[key(b)]==1 else 'Review'
                method='Flight + colour + style + brand'
        yield dict(Case='TR-'+tag,Tag=tag,Status=status,Location=matches[0]['station'] if len(matches)==1 else 'Verify location',
                   Evidence=method,Reports=', '.join(str(r['report_id']) for r in matches))
