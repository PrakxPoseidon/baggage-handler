import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chat
import investigate
import setup_ai


class ModelSetupTests(unittest.TestCase):
    def test_save_without_network(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup_ai.storage,'ROOT',Path(folder)), \
             patch.object(setup_ai.sys,'argv',['setup_ai.py','--no-browser']), \
             patch.object(setup_ai.sys.stdin,'isatty',return_value=True), \
             patch('setup_ai.getpass',side_effect=['example-only-test-key','FREE']), \
             patch('subprocess.call',return_value=0) as launch, patch('chat.urlopen') as network:
            self.assertEqual(setup_ai.main(),0)
            self.assertIn('GEMINI_FREE_API_KEY=example-only-test-key',(Path(folder)/'.env').read_text())
            self.assertEqual(launch.call_args.kwargs['env']['LLM_PROVIDER'],'gemini')
            network.assert_not_called()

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

