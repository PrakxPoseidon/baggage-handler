"""Scenario tests for BG-01 through BG-14. No remote services."""
from datetime import timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch,MagicMock
import os
import controls,workflow,bridge
from agents import orchestrate
from seed import generate,NOW
from storage import local_read

class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=orchestrate(generate())
        cls.reports=[r['rows'] for r in cls.result['reports']]

    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db=patch.object(workflow,'DB',Path(temp.name)/'saudia-workflow.sqlite3')
        db.start()
        self.addCleanup(db.stop)
        self.source=generate()
        self.bag=self.source['baggage_item'][-1]
        self.ctx=self.source['transfer_context'][-1]
        self.leg=self.source['flight_leg'][-1]
        self.tag=self.bag['bag_tag_number']
        self.start=self.bag['acceptance_timestamp']

    def flagged(self,number):
        rows=orchestrate(self.source)['reports'][number-1]['rows']
        return next((r for r in rows if r.get('Tag')==self.tag),None)

    def test_01_margin(self):
        for n,expected in [(-1,True),(9,True),(10,False)]:
            self.leg['estimated_departure_time']=self.start+timedelta(minutes=self.ctx['minimum_minutes']+n)
            self.assertEqual(bool(self.flagged(1)),expected)

    def test_02_stage_loss_and_order(self):
        stages=['Drop','Screening','Sorted','Transfer','Loaded','Unloaded','Carousel']
        chain=[dict(scan_timestamp=NOW+timedelta(minutes=i*5),scan_result_status='OK',scan_point_type=s) for i,s in enumerate(stages)]
        def check(scans):
            return controls.gaps(scans,NOW,NOW+timedelta(hours=4),NOW+timedelta(minutes=30),False,NOW+timedelta(hours=2))
        self.assertEqual(check(chain),[])
        for i,s in enumerate(stages):self.assertIn('Missing '+s,check(chain[:i]+chain[i+1:]))
        chain[1]['scan_timestamp']=NOW+timedelta(minutes=18)
        self.assertIn('Out of order Screening',check(chain))
        chain[2]['scan_result_status']='Failed'
        self.assertIn('Failed scan',check(chain))
        self.assertTrue(any('20 min' in s for s in controls.gaps(chain[:1],NOW,NOW+timedelta(minutes=20),NOW+timedelta(hours=2))))

    def test_03_load_and_swap(self):
        load=self.source['weight_balance'][-1]
        load.update(cargo_weight_kg=100,max_takeoff_weight_kg=80000)
        self.ctx['aircraft_changed']=False
        self.assertFalse(self.flagged(3))
        self.ctx['aircraft_changed']=True
        self.assertTrue(self.flagged(3))
        self.ctx['aircraft_changed']=False
        load['cargo_weight_kg']=20000
        self.assertTrue(self.flagged(3))

    def test_04_gate_and_cancel(self):
        self.leg['flight_status']='Scheduled'
        self.ctx['gate_changed']=False
        self.assertFalse(self.flagged(4))
        self.ctx['gate_changed']=True
        self.assertTrue(self.flagged(4))
        self.leg['flight_status']='Cancelled'
        self.assertEqual(self.flagged(4)['Action'],'Reroute')

    def test_05_rank(self):
        rows=self.reports[4]
        rates=[float(x['Rate'][:-1]) for x in rows]
        self.assertEqual(rates,sorted(rates,reverse=True))
        for r,v in zip(rows,rates):self.assertEqual(v,round(100*r['Incidents']/r['Bags'],1))

    def test_06_late_and_missing(self):
        self.bag['interline_indicator']=True
        key=self.bag['baggage_item_id']
        self.source['partner_message']=[dict(baggage_item_id=key,message_type=kind,received_at=self.start) for kind in ['BSM','BTM']]
        self.assertFalse(self.flagged(6))
        self.source['partner_message'][-1]['received_at']=self.start+timedelta(minutes=6)
        self.assertIn('Late BTM',self.flagged(6)['Evidence'])
        self.source['partner_message'][-1]['received_at']=NOW+timedelta(minutes=1)
        self.assertIn('Missing BTM',self.flagged(6)['Evidence'])

    def test_07_hold(self):
        self.bag['security_screening_status']='Hold'
        self.assertTrue(self.flagged(7))
        self.assertEqual(self.flagged(10)['Action'],'Check with screening desk')

    def test_08_causal_replay(self):
        before=self.result['timeline'][self.tag]['scores'][0]
        self.bag['security_screening_status']='Hold'
        self.leg['flight_status']='Cancelled'
        self.source['weight_balance'][-1]['cargo_weight_kg']=100000
        self.ctx.update(flight_update_at=NOW,screening_update_at=NOW,load_update_at=NOW)
        d=orchestrate(self.source)
        self.assertEqual(before,d['timeline'][self.tag]['scores'][0])
        v=d['validation']
        self.assertEqual((v['trained'],v['heldOut']),(912,240))
        self.assertTrue(0<=v['snapshot']['brier']<=1)
        self.assertTrue(all(len(t['scores'])==len(t['events'])+1 for t in d['timeline'].values()))

    def test_09_inbox_and_retry(self):
        r=orchestrate(self.source)
        workflow.sync(r);workflow.sync(r)
        tag=r['reports'][8]['rows'][0]['Tag']
        workflow.update(dict(tag=tag,action='Delivery'))
        workflow.sync(r)
        d=workflow.view(tag)
        self.assertEqual(d['alert']['choice'],'Delivery')
        self.assertEqual(len([x for x in d['history'] if x['event']=='Alert']),1)
        fake=MagicMock()
        fake.open.side_effect=TimeoutError()
        with patch.dict(os.environ,RELAY_ALERTS_URL='https://example.invalid/api',RELAY_ALERTS_TOKEN='demo'),patch('bridge.urllib.request.build_opener',return_value=fake):
            with self.assertRaises(TimeoutError):bridge.deliver('alerts',True,1)
            key=fake.open.call_args.args[0].get_header('Idempotency-key')
            fake.open.side_effect=None
            fake.open.return_value.__enter__.return_value.status=202
            self.assertEqual(bridge.deliver('alerts',True,1),1)
            self.assertEqual(fake.open.call_args.args[0].get_header('Idempotency-key'),key)

    def test_simulation_isolation(self):
        import app
        with patch.object(app,'snapshot',self.source):
            app.report.cache_clear()
            try:
                app.report('All',self.leg['flight_number'],'All')
                self.assertFalse(workflow.DB.exists())
                app.report('All','','All')
                self.assertTrue(workflow.DB.exists())
            finally:app.report.cache_clear()

    def test_10_station(self):
        r=orchestrate(self.source,'RUH')['reports']
        self.assertTrue(all(x['Station']=='RUH' and x['Action'] for x in r[9]['rows']))
        self.assertEqual({x['Tag'] for x in r[9]['rows']},{x['Tag'] for x in r[7]['rows'] if x['Priority']=='High'})

    def test_11_passenger_cap(self):
        bags=[dict(flight_leg_id=5,pax_profile_id=6,baggage_item_id=i,bag_tag_number=str(i),acceptance_timestamp=NOW) for i in (1,2)]
        expense={i:dict(interim_expense_usd=9.25,receipt_verified=True,usd_per_sdr=1,mc99_applicable=True,special_declaration=False) for i in (1,2)}
        case=dict(compensation_currency_code='USD',compensation_amount=751.10)
        result=list(controls.costs([(b,case) for b in bags],expense,{1:12,2:12}))
        self.assertTrue(all(x['Review']=='Above passenger reference' and x['USD']==772.35 for _,_,x in result))

    def test_12_found_and_ambiguity(self):
        r=orchestrate(self.source)
        workflow.sync(r)
        cases=r['reports'][11]['rows']
        self.assertTrue({'Candidate','Matched','Review','Investigating'}<={c['Status'] for c in cases})
        c=next(c for c in cases if c['Status']=='Candidate')
        p=dict(tag=c['Tag'],actor='Desk',state='Open')
        with self.assertRaises(ValueError):workflow.update(dict(p,action='Return'))
        workflow.update(dict(p,action='Verify'))
        workflow.update(dict(p,state='Verified',action='Return'))
        workflow.sync(r)
        self.assertEqual(workflow.view(c['Tag'])['trace']['state'],'Returned')

    def test_13_custody(self):
        cases=self.reports[12]
        self.assertEqual(sum(r['Reports'] for r in cases),sum(x['irregularity_type_code'] in ('Damage','Pilferage') for x in self.source['baggage_irregularity']))
        self.assertTrue(all(x['Observed'] in ('Loaded','Unloaded','Carousel') for x in cases))
        chain=[dict(observed_condition='Clear',scan_point_type='Sorted'),dict(observed_condition='Damage',scan_point_type='Loaded',ground_handler_id=3,scan_device_code='RUH-1')]
        self.assertEqual(controls.attribution(chain,'Damage'),('Sorted','Loaded',3,'RUH'))

    def test_14_manifest(self):
        k=self.reports[13]
        self.assertEqual(k[0]['Bags'],sum(row['Bags'] for row in k[1:]))
        self.assertEqual((k[0]['Passengers'],k[0]['Tracked']),(1056,1152))
        self.source['weight_balance'][0]['passenger_count_total']+=500
        self.assertEqual(orchestrate(self.source)['reports'][13]['rows'],k)
        self.source['transfer_manifest'].pop()
        with self.assertRaises(ValueError):orchestrate(self.source)

