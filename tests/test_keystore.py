"""API keys entered in the CALM panel: precedence, OS-keyring round trip, and that a key never lands on disk or in logs.

  python3 -I -m unittest discover -s tests
The real-keyring test runs only where secret-tool and a D-Bus session are available (Linux desktop, or
dbus-run-session with gnome-keyring unlocked); the rest use a fake store.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent / 'app' / 'engine'
sys.path.insert(0, str(ENGINE))
import keystore  # noqa: E402

VARS = ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'GEMINI_API_KEY')
KEY = 'sk-ant-api03-CALMTESTKEY-0123456789abcdefWXYZ'


def reset():
    keystore._memory.clear()
    keystore._origin.clear()
    keystore._checked.clear()


class FakeStore:
    def __init__(self):
        self.saved = {}

    def install(self, test):
        originals = (keystore._os_load, keystore._os_save, keystore._os_delete, keystore.backend)
        keystore._os_load = lambda var: self.saved.get(var)
        keystore._os_save = lambda var, key: self.saved.__setitem__(var, key)
        keystore._os_delete = lambda var: self.saved.pop(var, None)
        keystore.backend = lambda: 'Fake keyring'

        def restore():
            keystore._os_load, keystore._os_save, keystore._os_delete, keystore.backend = originals
        test.addCleanup(restore)
        return self


class KeystoreTests(unittest.TestCase):
    def setUp(self):
        self.env = {v: os.environ.pop(v, None) for v in VARS}
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) for k, v in self.env.items() if v is not None])
        reset()
        self.store = FakeStore().install(self)

    def test_save_reload_forget(self):
        st = keystore.set_key('Anthropic', KEY, True)
        self.assertEqual((st['source'], st['last4']), ('keychain', 'WXYZ'))
        self.assertNotIn(KEY, json.dumps(st))
        self.assertNotIn('ANTHROPIC_API_KEY', os.environ, 'a key must not be put in os.environ, where child processes inherit it')
        reset()  # next engine start
        self.assertEqual(keystore.get('ANTHROPIC_API_KEY'), KEY)
        keystore.forget('Anthropic')
        reset()
        self.assertEqual(keystore.get('ANTHROPIC_API_KEY'), '')

    def test_session_only_is_not_saved_and_replaces_a_saved_key(self):
        keystore.set_key('OpenAI', 'sk-proj-saved-0000000000', True)
        st = keystore.set_key('OpenAI', 'sk-proj-session-111111111', False)
        self.assertEqual(st['source'], 'session')
        self.assertEqual(self.store.saved, {})
        reset()
        self.assertEqual(keystore.get('OPENAI_API_KEY'), '')

    def test_environment_takes_precedence_and_is_not_managed(self):
        os.environ['GEMINI_API_KEY'] = 'AIzaFromEnvironment000000'
        self.assertEqual(keystore.status('Gemini')['source'], 'environment')
        with self.assertRaises(keystore.KeyError_):
            keystore.set_key('Gemini', 'AIzaFromThePanel00000000', True)
        with self.assertRaises(keystore.KeyError_):
            keystore.forget('Gemini')
        self.assertEqual(self.store.saved, {})

    def test_rejects_malformed_keys_without_echoing_them(self):
        for bad in ('short', 'has space in it 123456', 'quote"; rm -rf ~ #12345', 'x' * 600, 123):
            with self.assertRaises(keystore.KeyError_) as caught:
                keystore.set_key('Anthropic', bad, True)
            self.assertNotIn(str(bad), str(caught.exception))
        with self.assertRaises(keystore.KeyError_):
            keystore.set_key('Nope', KEY, True)


@unittest.skipUnless(keystore.backend() == 'Secret Service keyring' and os.environ.get('CALM_TEST_REAL_KEYRING'),
                     'set CALM_TEST_REAL_KEYRING=1 with an unlocked Secret Service keyring')
class RealKeyringTest(unittest.TestCase):
    def test_round_trip(self):
        reset()
        os.environ.pop('GEMINI_API_KEY', None)
        keystore.set_key('Gemini', 'AIzaRealKeyringTest0000abcd', True)
        reset()
        self.assertTrue(keystore.get('GEMINI_API_KEY').endswith('abcd'))
        keystore.forget('Gemini')
        reset()
        self.assertEqual(keystore.get('GEMINI_API_KEY'), '')


class BridgeKeyRoutesTest(unittest.TestCase):
    """Runs the real bridge, sends a key through /keys/set, and checks it never reaches a file under the data dir."""

    def setUp(self):
        self.data = Path(tempfile.mkdtemp(prefix='calm-keys-'))
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if k not in VARS and k != 'DBUS_SESSION_BUS_ADDRESS'}
        env.update(CALM_DATA=str(self.data), CALM_PORT=str(self.port))
        self.proc = subprocess.Popen([sys.executable, '-I', '-B', str(ENGINE / 'bridge.py')], cwd=str(ENGINE), env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(self.proc.kill)
        for _ in range(100):
            if (self.data / 'bridge.token').exists():
                try:
                    socket.create_connection(('127.0.0.1', self.port), 0.2).close()
                    break
                except OSError:
                    pass
            time.sleep(0.1)
        self.token = (self.data / 'bridge.token').read_text().strip()

    def call(self, route, body=None):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, route), method='GET' if body is None else 'POST',
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={'X-CALM-Token': self.token, 'Content-Type': 'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_session_key_flow_and_no_key_on_disk(self):
        code, st = self.call('/keys/status', {})
        self.assertEqual(code, 200)
        self.assertIsNone(st['backend'], 'no D-Bus session here, so no keyring')
        self.assertFalse(st['providers']['Anthropic']['configured'])
        code, err = self.call('/keys/set', {'provider': 'Anthropic', 'key': KEY, 'persist': True})
        self.assertEqual((code, err.get('error_code')), (400, 'KEY_REQUEST'))
        self.assertNotIn(KEY, json.dumps(err))
        code, ok = self.call('/keys/set', {'provider': 'Anthropic', 'key': KEY, 'persist': False})
        self.assertEqual(code, 200)
        self.assertEqual(ok['status']['last4'], 'WXYZ')
        self.assertNotIn(KEY, json.dumps(ok))
        code, health = self.call('/health')
        self.assertTrue(health['providers']['Anthropic']['credential'].startswith('available (this session only'))
        self.assertNotIn(KEY, json.dumps(health))
        code, gone = self.call('/keys/forget', {'provider': 'Anthropic'})
        self.assertFalse(gone['status']['configured'])
        self.proc.kill()
        out = self.proc.communicate()[0]
        self.assertNotIn(KEY.encode(), out)
        for f in self.data.rglob('*'):
            if f.is_file():
                self.assertNotIn(KEY.encode(), f.read_bytes(), f)
        self.assertNotIn(KEY[-12:].encode(), b''.join(f.read_bytes() for f in self.data.rglob('*') if f.is_file()))


if __name__ == '__main__':
    unittest.main()
