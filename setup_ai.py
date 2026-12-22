"""Private, interactive Gemini Free Tier setup. Run in a local terminal."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError
import webbrowser

import storage  # Load the same .env as the app.
import chat

CONSOLES = {
    'gemini': ('GEMINI_FREE_API_KEY', 'https://aistudio.google.com/apikey'),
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
    print('Use a NEW key from a Google AI Studio Free Tier project with no billing linked.')
    print('This step saves the key locally. It makes no API requests.')
    updates = {}
    for name,(variable,url) in CONSOLES.items():
        print(name, url)
        if not args.no_browser:
            webbrowser.open_new_tab(url)
        print('Check your project at https://aistudio.google.com/projects')
        print('Paste ONLY the key below, then press Enter. Nothing will appear while you paste.')
        while True:
            key = getpass('Gemini key (hidden, Enter alone cancels): ').strip()
            key = key.removeprefix(variable+'=').strip().strip('"').strip("'")
            if not key:
                print('Cancelled. No settings changed.')
                return 1
            if 12<=len(key)<=512 and key.isascii() and key.isprintable() and ' ' not in key:
                break
            print('That does not look like a key. Paste the complete key from AI Studio.')
        if getpass('Confirm Free Tier with billing OFF. Type FREE and press Enter (hidden): ').strip().upper()!='FREE':
            print('Free Tier not confirmed. No key saved.')
            return 1
        updates[variable] = key
    if not updates:
        print('No settings changed.')
        return 0
    updates['LLM_PROVIDER'] = 'gemini'
    save_settings(storage.ROOT/'.env', updates)
    print('Saved locally in',storage.ROOT/'.env')
    print('No connection test performed. Use python setup_ai.py --check to test separately.')
    print('Opening a fresh Relay server. Use the new browser tab and keep this terminal open.')
    import subprocess
    env=os.environ.copy()
    env.update(updates)
    env['RELAY_OPEN_CHAT']='1'
    return subprocess.call([sys.executable,'-B',str(storage.ROOT/'start_relay.py')],env=env)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
