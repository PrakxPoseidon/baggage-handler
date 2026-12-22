import tempfile, unittest, os, shutil
from pathlib import Path
from unittest.mock import patch
import portfolio as pf
import investigate
from app import query


class StudioTests(unittest.TestCase):
    def setUp(self):
        pf.ensure()
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'test.sqlite3'
        shutil.copy(pf.FILE,path)
        config=patch.object(pf,'FILE',path)
        config.start()
        self.addCleanup(config.stop)

    def test_totals(self):
        d=pf.dashboard({})
        t=d['totals']
        self.assertEqual(t['bags'],120000)
        self.assertEqual(t['issues'],1787)
        self.assertEqual(t['cost'],sum(row['cost'] for row in pf.export({})))
        self.assertEqual(len(d['months']),24)
        self.assertEqual(len(d['routes']),12)
        with pf.db() as conn:
            self.assertFalse(conn.execute('PRAGMA foreign_key_check').fetchall())
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_story(self):
        q={'route':'DXB-LHR','start':'2026-09'}
        d=pf.dashboard(q)
        self.assertEqual(d['comparison']['issues'],38)
        self.assertEqual(d['totals']['issues'],129)
        filtered=pf.dashboard(dict(q,cause='Partner handoff'))
        self.assertEqual(filtered['totals']['bags'],2133)
        self.assertEqual(filtered['totals']['issues'],79)
        self.assertEqual(pf.dashboard({'route':'DXB-LHR','kind':'Damage','cause':'Missed scan','start':'2026-12'})['totals']['issues'],len(pf.export({'route':'DXB-LHR','kind':'Damage','cause':'Missed scan','start':'2026-12'})))

    def test_approval(self):
        with pf.db() as con:
            tag=con.execute("SELECT tag FROM claim WHERE status='Open' LIMIT 1").fetchone()[0]
        r=pf.detail(tag)
        def act(row,action,actor='Sam',amount=0):
            return pf.change(dict(row,action=action,actor=actor,amount=amount))
        a=act(r,'Assign')
        with self.assertRaises(ValueError):act(r,'Assign')
        with self.assertRaises(ValueError):act(a,'Approve')
        with self.assertRaises(ValueError):act(a,'Recover',amount=1)
        b=act(a,'Approve','Other')
        with self.assertRaises(ValueError):act(b,'Recover',amount=b['cost']+1)
        c=act(b,'Recover',amount=1)
        self.assertEqual(c['status'],'Partial')
        d=act(c,'Recover',amount=c['balance'])
        self.assertEqual((d['balance'],d['status'],len(d['events'])),(0,'Resolved',5))

    def test_chat_stream(self):
        events=[]
        req=dict(question='Compare Dubai to London in September to December 2026',provider='local')
        r=investigate.run(req,query,events.append)
        self.assertIn('129 incidents',r['answer'])
        self.assertIn('38 incidents',r['answer'])
        self.assertTrue(any(e['state']=='Dispatched' for e in events))
        self.assertEqual(events[-1]['state'],'Complete')
        reply=investigate.run(dict(req,question='What about 2025?',previous=r['previous']),query,events.append)
        self.assertIn('38 incidents',reply['answer'])
        unrelated=investigate.run(dict(req,question='Who is Ronaldo?'),query,events.append)
        self.assertFalse(unrelated['agents'])

    def test_groq_fallback(self):
        with patch.dict(os.environ,{'GROQ_API_KEY':'test','GEMINI_API_KEY':'test'}),patch('chat.synthesize',side_effect=[TimeoutError(),'Summary']) as mock:
            r=investigate.run(dict(question='2026 portfolio summary',provider='auto'),query,lambda event:None)
            self.assertEqual([call.args[1] for call in mock.call_args_list],['groq','gemini'])
            self.assertEqual(r['provider'],'gemini')

    def test_invalid_filter(self):
        with self.assertRaises(ValueError):pf.dashboard({'start':'2026-07','end':'2025-01'})
        with self.assertRaises(ValueError):pf.export({'cause':'Other'})
