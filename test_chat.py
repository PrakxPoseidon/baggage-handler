import io,json,os,unittest
from unittest.mock import patch
import chat
from agents import orchestrate
from storage import local_read

class ChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=orchestrate(local_read())

    def test_local(self):
        with patch.object(chat,'PROVIDER','local'):
            result=chat.answer({'question':'Which bags need priority handling?'},self.data,'All')
            self.assertIn('108 high-priority',result['answer'])
            self.assertEqual(result['agents'],['Dispatch'])
            self.assertIn('7120001240',chat.answer({'question':'Investigate bag 7120001240'},self.data,'All')['answer'])

    def test_adapters(self):
        cases=[
            ('gemini','GEMINI_API_KEY','X-goog-api-key','generativelanguage.googleapis.com',
             {'candidates':[{'content':{'parts':[{'text':'Test response'}]}}]}),
            ('grok','XAI_API_KEY','Authorization','api.x.ai',
             {'output':[{'content':[{'type':'output_text','text':'Test response'}]}]})]
        for provider,key,header,host,payload in cases:
            with self.subTest(provider=provider),patch.object(chat,'PROVIDER',provider),patch.dict(os.environ,{key:'local-test-only'}),patch.object(chat,'urlopen') as send:
                send.return_value=io.BytesIO(json.dumps(payload).encode())
                answer=chat.answer({'question':'passenger alerts'},self.data,'All')
                self.assertEqual(answer['answer'],'Test response')
                req=send.call_args.args[0]
                self.assertEqual(req.host,host)
                self.assertIn('local-test-only',req.get_header(header))
                self.assertNotIn(b'local-test-only',req.data)
                self.assertNotIn(b'@example.invalid',req.data)
                send.side_effect=TimeoutError()
                self.assertIn('warning',chat.answer({'question':'costs'},self.data,'All'))

