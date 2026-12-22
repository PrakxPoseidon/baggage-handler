import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chat
import investigate
import setup_ai


class ModelSetupTests(unittest.TestCase):
    def test_block_paid_providers(self):
        with patch.dict(os.environ,{'XAI_API_KEY':'fake','GROQ_API_KEY':'fake','GEMINI_API_KEY':'fake','GEMINI_FREE_API_KEY':''}):
            for pref in ['grok','groq','auto','grok_gemini','gemini']:
                self.assertEqual(investigate.providers(pref),[])
                with self.assertRaises(ValueError):chat.synthesize({},pref)
            os.environ['GEMINI_FREE_API_KEY']='fake'
            self.assertEqual(chat.providers('gemini'),['gemini'])
            self.assertEqual(chat.providers('grok'),[])

    def test_settings_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'.env'
            path.write_text('RELAY_SOURCE=sqlite\nGEMINI_FREE_API_KEY=\nGEMINI_API_KEY=existing\n')
            setup_ai.save_settings(path,{'GEMINI_FREE_API_KEY':'example','LLM_PROVIDER':'gemini'})
            saved=path.read_text()
            self.assertIn('RELAY_SOURCE=sqlite',saved)
            self.assertIn('GEMINI_API_KEY=existing',saved)
            self.assertEqual(saved.count('GEMINI_FREE_API_KEY='),1)
            self.assertIn('LLM_PROVIDER=gemini',saved)

