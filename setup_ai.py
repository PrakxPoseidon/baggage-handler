"""Private, interactive Grok and Gemini setup. Run in a local terminal."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError
import webbrowser

import storage  # Load the same .env as the app.
import chat

CONSOLES = {
    'grok': ('XAI_API_KEY', 'https://console.x.ai/team/default/api-keys'),
    'gemini': ('GEMINI_API_KEY', 'https://aistudio.google.com/apikey'),
}


def save_settings(path, updates):
    template = path if path.exists() else path.with_name('.env.example')
    lines = template.read_text(encoding='utf-8-sig').splitlines() if template.exists() else []
    pending = dict(updates)
    output = []
    for line in lines:
        name = line.partition('=')[0].strip()
        if name in updates:
            if name in pending:
                output.append(name + '=' + pending.pop(name))
        else:
            output.append(line)
    output.extend(k+'='+v for k,v in pending.items())
    with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix='.env.', delete=False, encoding='utf8') as f:
        temp = Path(f.name)
        f.write('\n'.join(output)+'\n')
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def check(name):
    if not chat.providers(name):
        print(name, '- no key configured')
        return False
    try:
        reply = chat.synthesize({'question':'Reply with OK.'}, name, 'This is a connectivity test. Reply only OK.')
        if not reply.strip():
            raise ValueError()
    except HTTPError as exc:
        print(name, '- HTTP', exc.code, '- check key, access, model and quota.')
        return False
    except Exception as exc:
        print(name, '- connection test failed:', type(exc).__name__)
        return False
    print(name, '- model responded successfully.')
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Test configured providers only. Sends a short test prompt.')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    if args.check:
        return 0 if all([check(name) for name in CONSOLES]) else 1
    if not sys.stdin.isatty():
        print('Open a local terminal and run python setup_ai.py')
        return 1
    print('Enter keys only here. Input is hidden. Enter skips a provider.')
    print('Each entered key is tested with one short request which may use paid quota.')
    updates = {}
    for name,(variable,url) in CONSOLES.items():
        print(name, url)
        if not args.no_browser:
            webbrowser.open_new_tab(url)
        key = getpass(variable+' (hidden): ').strip()
        if not key:
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]{12,512}',key):
            print('Unexpected key format. Existing settings preserved.')
            continue
        previous = os.environ.get(variable)
        os.environ[variable] = key
        if check(name):
            updates[variable] = key
        elif previous is not None:
            os.environ[variable] = previous
        else:
            del os.environ[variable]
    if not updates:
        print('No settings changed.')
        return 0
    updates['LLM_PROVIDER'] = 'grok_gemini'
    save_settings(storage.ROOT/'.env', updates)
    print('Saved verified keys locally. Restart Relay and select Grok then Gemini in Agent chat.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
