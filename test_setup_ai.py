import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chat
import investigate
import setup_ai


class ModelSetupTests(unittest.TestCase):
    def test_grok_then_gemini(self):
        with patch.dict(os.environ,{'XAI_API_KEY':'fake','GEMINI_API_KEY':'fake'}):
            self.assertEqual(investigate.providers('grok_gemini'),['grok','gemini'])
            self.assertEqual(investigate.providers('grok'),['grok'])
            with patch('chat.synthesize',side_effect=[TimeoutError(),'demo response']) as model:
                result=investigate.run(dict(question='2026 portfolio summary',provider='grok_gemini'),None,lambda e:None)
                self.assertEqual(result['provider'],'gemini')
                self.assertEqual([call.args[1] for call in model.call_args_list],['grok','gemini'])
            del os.environ['XAI_API_KEY']
            self.assertEqual(chat.providers('grok_gemini'),['gemini'])

    def test_settings_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'.env'
            path.write_text('RELAY_SOURCE=sqlite\nXAI_API_KEY=\nGEMINI_API_KEY=existing\n')
            setup_ai.save_settings(path,{'XAI_API_KEY':'example','LLM_PROVIDER':'grok_gemini'})
            saved=path.read_text()
            self.assertIn('RELAY_SOURCE=sqlite',saved)
            self.assertIn('GEMINI_API_KEY=existing',saved)
            self.assertEqual(saved.count('XAI_API_KEY='),1)
            self.assertIn('LLM_PROVIDER=grok_gemini',saved)

