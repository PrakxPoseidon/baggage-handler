"""Deterministic orchestration for the operational transfer cohort."""
from datetime import timedelta
from collections import defaultdict,Counter
from seed import ROOT,json
from controls import gaps, attribution, observations, train, costs, manifest_check, match_cases

REGISTER=json.loads((ROOT/'register.json').read_text())
NAMES=['Transfer','Transfer','Load control','Transfer','Performance','Handoff','Handoff',
       'Prediction','Passenger care','Dispatch','Recovery','Recovery','Performance','Performance']

def performance(rows,closed,handlers,expense,delivery):
    groups=defaultdict(Counter)
    partners=defaultdict(Counter)
    hot=defaultdict(list)
    causes=Counter()
    passengers=set()
    for b,incident in closed:
        passengers.add((b['flight_leg_id'],b['pax_profile_id']))
        station=b['origin_airport_code']
        for c in [groups[station,b['handler_name'],b['shift_name']],partners[b['partner']]]:
            c['bags']+=1
            c['issues']+=bool(incident)
        if not incident:continue
        causes[incident['irregularity_type_description']]+=1
        kind=incident['irregularity_type_code']
        if kind in ('Damage','Pilferage'):
            before,point,h,s=attribution(b['chain'],kind)
            name=handlers[h]['handler_name'] if h else 'Unknown'
            hot[s,name,before,point,kind].append(b['bag_tag_number'])
    def rate(c):return round(100*c['issues']/c['bags'],1)
    for (s,h,shift),c in sorted(groups.items(),key=lambda p:-rate(p[1])):
        rows[5].append(dict(Station=s,Handler=h,Shift=shift,Bags=c['bags'],Incidents=c['issues'],Rate=f'{rate(c)}%',Action='Review shift' if rate(c)>15 else 'Monitor'))
    partner_rates=[dict(Partner=p,Bags=c['bags'],Incidents=c['issues'],Rate=f'{rate(c)}%') for p,c in partners.items() if p!='Direct']
    details=[]
    buckets=defaultdict(list)
    for b,case,item in costs(closed,expense,delivery):
        s=b['origin_airport_code']
        route=s+' → '+b['destination_airport_code']
        cause=case['irregularity_type_description']
        buckets[s,route,cause].append(item)
        details.append(item|dict(Route=route,Cause=cause))
    for (s,r,c),items in buckets.items():
        sums={k:round(sum(x[k] for x in items),2) for k in ('USD','Compensation','Interim','Delivery')}
        rows[11].append(dict(Station=s,Route=r,Cause=c,Bags=len(items),**sums,Average=round(sums['USD']/len(items),2)))
    rows[11].sort(key=lambda x:-x['USD'])
    for (s,h,before,point,kind),tags in sorted(hot.items(),key=lambda kv:-len(kv[1])):
        rows[13].append(dict(Station=s,Handler=h,Previous=before,Observed=point,Claim=kind,Reports=len(tags),Bags=', '.join(tags)))
    pax=len(passengers)
    for c,n in [('All causes',sum(causes.values())),*causes.most_common()]:
        rows[14].append(dict(Cause=c,Bags=n,Passengers=pax,Per_1000=round(n*1000/pax,2) if pax else None,Tracked=len(closed)))
    return partner_rates,details

def orchestrate(data,station='All',destination='All'):
    manifest_check(data)
    def index(t,k):
        result={r[k]:r for r in data[t]}
        if len(result)!=len(data[t]):raise ValueError('Duplicate key in '+t)
        return result
    legs=index('flight_leg','flight_leg_id')
    loads=index('weight_balance','flight_leg_id')
    handlers=index('ground_handler','ground_handler_id')
    contexts=index('transfer_context','baggage_item_id')
    incidents=index('baggage_irregularity','baggage_item_id')
    scans,messages=defaultdict(list),defaultdict(list)
    for s in data['baggage_scan']:scans[s['baggage_item_id']].append(s)
    for m in data['partner_message']:messages[m['baggage_item_id']].append(m)
    history,closed,active=[],[],[]
    rows=defaultdict(list)
    profiles=[]
    retrospective=[]
    for bag in data['baggage_item']:
        i,l=bag['baggage_item_id'],bag['flight_leg_id']
        ctx=contexts[i]
        b=bag|ctx|legs[l]|loads[l]|handlers[ctx['ground_handler_id']]
        chain=sorted(scans[i],key=lambda s:(s['scan_timestamp'],s['scan_sequence_number']))
        b.update(chain=chain,messages=messages[i])
        selected=station in ('All',b['origin_airport_code']) and destination in ('All',b['destination_airport_code'])
        if b['current_status']=='Closed':
            points=observations(b,chain)
            history.append((b['snapshot_at'].date(),tuple(p[-1] for p in points),int(i in incidents)))
            if selected:
                closed.append((b,incidents.get(i)))
                # Check post-departure custody separately, outside the feature window.
                departed=next((s['scan_timestamp'] for s in chain if s['scan_point_type']=='Rebooked'),None)
                etd=b['estimated_departure_time']+timedelta(hours=3 if departed else 0)
                arrival=etd+timedelta(hours=5)
                errors=gaps(chain,b['acceptance_timestamp'],arrival+timedelta(hours=2),etd,False,arrival)
                if errors:retrospective.append(dict(Bag=b['bag_tag_number'],Station=b['origin_airport_code'],Evidence=', '.join(errors)))

        else:
            profiles.append(b)
            if selected:active.append(b)
    model,metrics=train(tuple(history))
    partners,details=performance(rows,closed,handlers,index('expense_claim','baggage_item_id'),
        {r['baggage_item_id']:r['delivery_usd'] for r in data['delivery']})
    matches={m['Tag']:m for m in match_cases(profiles,data['found_report'])}
    traces={}
    for b in active:
        chain=[s for s in b['chain'] if s['scan_timestamp']<=b['snapshot_at']]
        events=observations(b,chain)
        _,_,margin,issues,x=events[-1]
        score=round(model(x)*100,1)
        high=score>=25 or margin<0 or 7 in issues or (4 in issues and b['flight_status']=='Cancelled')
        tag=b['bag_tag_number']
        base=dict(Tag=tag,Flight=b['flight_number'],Station=b['origin_airport_code'])
        for k,(reason,action) in issues.items():rows[k].append(base|dict(Evidence=reason,Action=action))
        scores=[dict(time=str(t),point=point,risk=round(model(vector)*100,1)) for t,point,_,_,vector in events]
        trace=' → '.join(f"{p['point']} {p['risk']}%" for p in scores[:-1])
        timeline=[dict(point=s['scan_point_type'],time=str(s['scan_timestamp']),device=s['scan_device_code'],status=s['scan_result_status']) for s in chain]
        traces[tag]=dict(events=timeline,scores=scores,partner=b['partner'],messages=sorted({m['message_type'] for m in b['messages'] if m['received_at']<=b['snapshot_at']}),handler=b['handler_name'])
        rows[8].append(base|dict(History=trace,Risk=score,Priority='High' if high else 'Watch'))
        if high:
            action=next((issues[k][1] for k in (7,4,2,1,6,3) if k in issues),'Check progress')
            rows[10].append(base|dict(Risk=score,Margin=f'{margin:+} min',Last_scan=chain[-1]['scan_point_type'] if chain else 'Missing',Action=action))
            rows[9].append(dict(Tag=tag,Recipient=b['contact'],Status='Preview',Message=f"Your bag on {b['flight_number']} may be delayed. Choose delivery or airport pickup."))
        if 2 in issues:rows[12].append(matches[tag])
    for n in (8,10):rows[n].sort(key=lambda r:-r['Risk'])
    return dict(reports=[r|dict(agent=NAMES[i-1],rows=rows[i]) for i,r in enumerate(REGISTER,1)],
                timeline=traces,closedGaps=retrospective,partners=partners,expenses=details,validation=metrics,active=len(active),trained=metrics['trained'],
                asof=str(max(c['snapshot_at'] for c in contexts.values())))
