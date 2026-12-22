import unittest, threading, json, http.client
from app import ThreadingHTTPServer, Handler, STATIONS, MODE
from seed import generate

class RelayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert MODE=='sqlite'
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self,path):
        c=http.client.HTTPConnection(*self.server.server_address,timeout=12)
        c.request('GET',path)
        res=c.getresponse()
        raw=res.read()
        c.close()
        self.assertEqual(res.status,200)
        return json.loads(raw) if path.startswith('/api') else raw

    def test_workflows(self):
        for p in ['/','/style.css','/app.js']:self.assertTrue(self.get(p))
        d=self.get('/api')
        reports=[r['rows'] for r in d['reports']]
        self.assertEqual(len(reports),14)
        self.assertTrue(all(reports))
        self.assertEqual(len(reports[7]),288)
        self.assertEqual(len(reports[8]),len(reports[9]))
        self.assertEqual(len(reports[11]),len(reports[1]))
        source=generate()
        k=reports[13][0]
        self.assertEqual(k['Bags'],len(source['baggage_irregularity']))
        self.assertEqual(k['Passengers'],sum(r['passenger_count_total'] for r in source['weight_balance'][:96]))
        self.assertEqual(sum(r['USD'] for r in reports[10]),sum(r['compensation_amount'] for r in source['baggage_irregularity'])+sum(r['delivery_usd'] for r in source['delivery']))
        for s in STATIONS:
            result=self.get('/api?station='+s)
            self.assertEqual(result['active'],72)
            self.assertTrue(all(b['Station']==s for b in result['reports'][7]['rows']))
        flight=next(r['Flight'] for r in reports[7] if r['Priority']=='Watch')
        sim=self.get('/api?cancel='+flight)
        self.assertEqual(sum(r['Flight']==flight for r in sim['reports'][9]['rows']),12)
        self.assertEqual(self.get('/api'),d)

    def test_sqlite_snapshot(self):
        from storage import DB,local_read
        from warehouse import verify
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as db:
            self.assertEqual(db.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('pragma foreign_key_check').fetchall(),[])
        d=local_read()
        verify(d)
        result=self.get('/api')
        self.assertEqual(result['source'],'sqlite')
        self.assertEqual(len(result['timeline']),288)
        self.assertEqual(sum(len(t['events']) for t in result['timeline'].values()),
                         sum(s['baggage_item_id']>1152 for s in d['baggage_scan']))
        self.assertTrue(all(e['point']!='Claimed' for t in result['timeline'].values() for e in t['events']))
