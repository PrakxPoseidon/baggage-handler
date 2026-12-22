"""One orchestrator, specialist decision agents, no external model calls."""
from collections import defaultdict, Counter
from math import exp
from seed import ROOT, json

REGISTER=json.loads((ROOT/'register.json').read_text())
NAMES=['Transfer','Transfer','Load control','Transfer','Performance','Handoff','Handoff',
       'Prediction','Passenger care','Dispatch','Recovery','Recovery','Performance','Performance']

def minutes(delta):
    return int(delta.total_seconds()//60)

def transfer(b,scans,now):
    margin=minutes(b['estimated_departure_time']-b['acceptance_timestamp'])-b['minimum_connect_time_minutes']
    age=minutes(now-scans[-1]['scan_timestamp'])
    gap=age>=20 or (minutes(now-b['acceptance_timestamp'])>=10 and not any(s['scan_point_type']=='Transfer' for s in scans))
    status=b['flight_status']
    return margin,age,{
        1:(margin<10,f'{margin:+} min margin','Prioritize transfer'),
        2:(gap,f"{scans[-1]['scan_point_type']} · {age} min ago",'Locate and rescan'),
        4:(status!='Scheduled' or b['gate_changed'],status+(' / new gate' if b['gate_changed'] else ''),'Reroute' if status=='Cancelled' else 'Confirm gate and timing')}

def load_control(b):
    spare=int(b['max_takeoff_weight_kg']-sum(b[k+'_kg'] for k in
        ['dry_operating_weight','takeoff_fuel','passenger_weight','cargo_weight','baggage_weight']))
    return {3:(spare<3000 or b['aircraft_changed'],f"{b['aircraft_type_code']} · {spare:,} kg spare"+(' · swap' if b['aircraft_changed'] else ''),'Review load with dispatcher')}

def handoff(b):
    return {6:(b['interline_indicator'] and not b['message_complete'],b['partner']+' · incomplete message','Request partner acknowledgement'),
            7:(b['security_screening_status']=='Hold','Screening hold','Check with screening desk')}

def features(b,scans,now):
    margin,age,checks=transfer(b,scans,now)
    checks.update(load_control(b))
    checks.update(handoff(b))
    return margin,age,{k:v[1:] for k,v in checks.items() if v[0]},[1]+[int(v[0]) for v in checks.values()]+[int(b['flight_status']=='Cancelled')]

def predict(history):
    # Batch logistic regression on closed transfers only
    if not history:raise ValueError('Closed transfers required')
    w=[0.0]*len(history[0][0])
    def score(x):return 1/(1+exp(-sum(a*c for a,c in zip(w,x))))
    for _ in range(85):
        grad=[0.0]*len(w)
        for x,y in history:
            err=y-score(x)
            for i,a in enumerate(x):grad[i]+=err*a
        for i,g in enumerate(grad):w[i]+=1.6*g/len(history)
    return lambda x:round(100*score(x))

def passenger_care(b):
    return dict(Tag=b['bag_tag_number'],Recipient=b['contact'],Status='Simulated',
                Message=f"Your bag on {b['flight_number']} may be delayed. Select delivery or airport pickup at the baggage desk.")

def recovery(b,found):
    tag=b['bag_tag_number']
    matches=found[tag]
    return dict(Case='TR-'+tag[-6:],Tag=tag,Status='Matched' if len(matches)==1 else 'Investigating',
                Location=matches[0]['station'] if len(matches)==1 else 'Verify location')

def performance(rows,closed,loads,delivery):
    groups=defaultdict(Counter)
    partners=defaultdict(Counter)
    hot=Counter()
    costs=defaultdict(list)
    causes=Counter()
    flights=set()
    for b,incident in closed:
        flights.add(b['flight_leg_id'])
        station=b['origin_airport_code']
        h=b['handler_name']
        for c in [groups[station,h,b['shift_name']],partners[b['partner']]]:
            c['bags']+=1
            c['issues']+=bool(incident)
        if not incident:continue
        cause=incident['irregularity_type_description']
        causes[cause]+=1
        costs[station,station+' → '+b['destination_airport_code'],cause].append(
            int(incident['compensation_amount'])+delivery.get(b['baggage_item_id'],0))
        kind=incident['irregularity_type_code']
        if kind in ('Damage','Pilferage'):hot[station,h,b['point'],kind]+=1
    def rate(c):return round(100*c['issues']/c['bags'],1)
    for (s,h,shift),c in sorted(groups.items(),key=lambda p:-rate(p[1])):
        rows[5].append(dict(Station=s,Handler=h,Shift=shift,Bags=c['bags'],Incidents=c['issues'],Rate=f'{rate(c)}%',Action='Review shift' if rate(c)>15 else 'Monitor'))
    for p,c in partners.items():
        if p!='Direct':rows[6].append(dict(Partner=p,Bags=c['bags'],Incidents=c['issues'],Rate=f'{rate(c)}%'))
    for (s,r,c),v in sorted(costs.items(),key=lambda p:-sum(p[1])):
        rows[11].append(dict(Station=s,Route=r,Cause=c,Bags=len(v),USD=sum(v),Average=round(sum(v)/len(v),2)))
    for (s,h,p,k),n in hot.most_common():
        rows[13].append(dict(Station=s,Handler=h,Last_scan=p,Claim=k,Reports=n))
    pax=sum(loads[i]['passenger_count_total'] for i in flights)
    for c,n in [('All causes',sum(causes.values())),*causes.most_common()]:
        rows[14].append(dict(Cause=c,Bags=n,Passengers=pax,Per_1000=round(n*1000/pax,2) if pax else None))

def orchestrate(data,station='All',destination='All'):
    def index(t,k):return {r[k]:r for r in data[t]}
    legs=index('flight_leg','flight_leg_id')
    loads=index('weight_balance','flight_leg_id')
    handlers=index('ground_handler','ground_handler_id')
    contexts=index('transfer_context','baggage_item_id')
    incidents=index('baggage_irregularity','baggage_item_id')
    scans,found=defaultdict(list),defaultdict(list)
    for s in data['baggage_scan']:scans[s['baggage_item_id']].append(s)
    for f in data['found_report']:found[f['bag_tag_number']].append(f)
    messages=defaultdict(set)
    for msg in data['partner_message']:
        key=msg['baggage_item_id']
        if msg['received_at']<=contexts[key]['snapshot_at']:
            messages[key].add(msg['message_type'])
    history,closed,active=[],[],[]
    rows=defaultdict(list)
    for bag in data['baggage_item']:
        i,l=bag['baggage_item_id'],bag['flight_leg_id']
        ctx=contexts[i]
        chain=sorted([s for s in scans[i] if s['scan_timestamp']<=ctx['snapshot_at']],key=lambda s:s['scan_timestamp'])
        if not chain:
            chain=[dict(scan_point_type='No scan',scan_timestamp=bag['acceptance_timestamp'],
                        minimum_connect_time_minutes=ctx['minimum_minutes'])]
        b=bag|ctx|legs[l]|loads[l]|handlers[ctx['ground_handler_id']]
        b['message_complete']={'BSM','BTM'}<=messages[i]
        b.update(minimum_connect_time_minutes=chain[0]['minimum_connect_time_minutes'],point=chain[-1]['scan_point_type'])
        selected=station in ('All',b['origin_airport_code']) and destination in ('All',b['destination_airport_code'])
        if b['current_status']=='Closed':
            history.append((features(b,chain,b['snapshot_at'])[3],int(i in incidents)))
            if selected:closed.append((b,incidents.get(i)))
        elif selected:active.append((b,chain))
    model=predict(history)
    performance(rows,closed,loads,{r['baggage_item_id']:r['delivery_usd'] for r in data['delivery']})
    partner_rates=rows.pop(6,[])
    btrace={}
    for b,chain in active:
        margin,age,issues,x=features(b,chain,b['snapshot_at'])
        score=model(x)
        high=score>=25 or margin<0 or 7 in issues or b['flight_status']=='Cancelled'
        base=dict(Tag=b['bag_tag_number'],Flight=b['flight_number'],Station=b['origin_airport_code'])
        for k,(reason,action) in issues.items():rows[k].append(base|dict(Evidence=reason,Action=action))
        trace=[s['scan_point_type']+' '+str(model(features(b,chain[:j+1],s['scan_timestamp'])[3]))+'%' for j,s in enumerate(chain)]
        timeline=[dict(point=s['scan_point_type'],time=str(s['scan_timestamp']),device=s.get('scan_device_code','Unknown'),status=s.get('scan_result_status','Missing')) for s in chain]
        btrace[base['Tag']]=dict(events=timeline,partner=b['partner'],messages=sorted(messages[b['baggage_item_id']]),handler=b['handler_name'])
        rows[8].append(base|dict(History=' → '.join(trace),Risk=score,Priority='High' if high else 'Watch'))
        if high:
            action=next((issues[k][1] for k in [7,4,2,1,6,3] if k in issues),'Check progress')
            rows[10].append(base|dict(Risk=score,Margin=f'{margin:+} min',Last_scan=b['point'],Action=action))
            rows[9].append(passenger_care(b))
        if 2 in issues:rows[12].append(recovery(b,found))
    for n in (8,10):rows[n].sort(key=lambda r:-r['Risk'])
    return dict(reports=[r|dict(agent=NAMES[i-1],rows=rows[i]) for i,r in enumerate(REGISTER,1)],
                timeline=btrace,partners=partner_rates,active=len(active),trained=len(history),
                asof=str(max(c['snapshot_at'] for c in contexts.values())))
