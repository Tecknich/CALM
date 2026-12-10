"""Parallel batch analysis: automatic retries of rate-limit/overload answers, a threaded engine, and the per-batch
ceiling under concurrent requests.

  python3 -I -m unittest discover -s tests
"""
import email.utils
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent / 'app' / 'engine'
sys.path.insert(0, str(ENGINE))
import retry  # noqa: E402
from budgets import BudgetStore, BudgetLimitError  # noqa: E402


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeOpener:
    """Answers with the given HTTP statuses in turn (200 = success)."""

    def __init__(self, statuses, headers=None):
        self.statuses = list(statuses)
        self.headers = headers or {}
        self.calls = 0

    def open(self, request, timeout=None):
        self.calls += 1
        status = self.statuses.pop(0)
        if status == 200:
            return _Response(b'{"ok": true}')
        raise urllib.error.HTTPError('https://example.invalid', status, 'x', self.headers, io.BytesIO(b'{}'))


class RetryTest(unittest.TestCase):
    def setUp(self):
        self.waits = []

    def read(self, opener, clock=time.monotonic):
        return retry.read(opener, object(), 5, 1000, sleep=self.waits.append, clock=clock)

    def test_success_first_time(self):
        data, attempts = self.read(FakeOpener([200]))
        self.assertEqual((data, attempts), (b'{"ok": true}', 1))
        self.assertEqual(self.waits, [])

    def test_rate_limit_then_success(self):
        opener = FakeOpener([429, 529, 200])
        data, attempts = self.read(opener)
        self.assertEqual((attempts, opener.calls, len(self.waits)), (3, 3, 2))
        self.assertTrue(all(0 < w <= retry.MAX_WAIT for w in self.waits))

    def test_retry_after_seconds_is_honored(self):
        self.read(FakeOpener([429, 200], {'Retry-After': '7'}))
        self.assertGreaterEqual(self.waits[0], 7)
        self.assertLess(self.waits[0], 8.01)

    def test_retry_after_ms_and_date(self):
        self.assertAlmostEqual(retry.retry_after({'retry-after-ms': '1500'}), 1.5)
        now = time.time()
        date = email.utils.formatdate(now + 20, usegmt=True)
        self.assertAlmostEqual(retry.retry_after({'Retry-After': date}, now=now), 20, delta=1.5)
        self.assertIsNone(retry.retry_after({'Retry-After': 'soon'}))

    def test_wait_is_capped(self):
        self.read(FakeOpener([503, 200], {'Retry-After': '3600'}))
        self.assertLessEqual(self.waits[0], retry.MAX_WAIT)

    def test_gives_up_after_max_attempts(self):
        opener = FakeOpener([429] * 10)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.read(opener)
        self.assertEqual(opener.calls, retry.MAX_ATTEMPTS)
        self.assertEqual(caught.exception.calm_attempts, retry.MAX_ATTEMPTS)

    def test_other_errors_are_not_retried(self):
        for status in (400, 401, 403, 404, 413):
            opener = FakeOpener([status, 200])
            with self.assertRaises(urllib.error.HTTPError):
                self.read(opener)
            self.assertEqual(opener.calls, 1, status)

    def test_network_errors_are_not_retried(self):
        class Broken:
            calls = 0

            def open(self, request, timeout=None):
                Broken.calls += 1
                raise urllib.error.URLError(TimeoutError('timed out'))
        with self.assertRaises(urllib.error.URLError):
            self.read(Broken())
        self.assertEqual(Broken.calls, 1)

    def test_no_retry_past_deadline(self):
        ticks = iter([0, retry.DEADLINE])
        opener = FakeOpener([429, 200], {'Retry-After': '5'})
        with self.assertRaises(urllib.error.HTTPError):
            self.read(opener, clock=lambda: next(ticks))
        self.assertEqual(opener.calls, 1)

    def test_transports_use_retry(self):
        # The approved request bytes are built once and reused, so a retry sends exactly the same request.
        for name in ('calm_llm.py', 'providers.py'):
            text = (ENGINE / name).read_text()
            self.assertIn('retry.read(', text, name)
            self.assertNotIn('.open(req,timeout=60) as response:\n            data=', text, name)


class BudgetTest(unittest.TestCase):
    def test_ceiling_holds_under_concurrency(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = BudgetStore(Path(tmp))
            batch = store.start(25, 'Anthropic', 'analyze')['batch_id']
            ok, refused = [], []

            def worker():
                for _ in range(10):
                    try:
                        ok.append(store.reserve(batch, 'Anthropic', 'analyze'))
                    except BudgetLimitError:
                        refused.append(1)
            threads = [threading.Thread(target=worker) for _ in range(8)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(sorted(ok), list(range(1, 26)))
            self.assertEqual(len(refused), 80 - 25)
            self.assertEqual(store.status(batch)['reserved'], 25)

    def test_large_batches_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(BudgetStore(Path(tmp)).start(5000, 'OpenAI', 'hybrid')['limit'], 5000)


class ThreadedEngineTest(unittest.TestCase):
    def test_requests_run_at_the_same_time(self):
        tmp = tempfile.mkdtemp()
        os.environ['CALM_DATA'] = tmp
        import bridge
        bridge.PORT = 0
        server = bridge.LocalServer(('127.0.0.1', 0), bridge.Handler)
        port = server.server_address[1]
        bridge.PORT = port
        original = bridge.execute
        bridge.execute = lambda path, d: (time.sleep(0.6), {'ok': path})[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def post():
                req = urllib.request.Request('http://127.0.0.1:%d/analyze' % port, b'{"x": 1}', method='POST',
                                             headers={'X-CALM-Token': bridge.TOKEN, 'Content-Type': 'application/json'})
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=10) as r:
                    self.assertEqual(json.loads(r.read()), {'ok': '/analyze'})
            start = time.monotonic()
            threads = [threading.Thread(target=post) for _ in range(6)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            elapsed = time.monotonic() - start
            self.assertLess(elapsed, 2.0, 'six 0.6 s requests should overlap, took %.1f s' % elapsed)
        finally:
            bridge.execute = original
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
