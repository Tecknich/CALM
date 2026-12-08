"""Offline tests for the spend cap and the Batch API path. No network, no keys."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import budget  # noqa: E402
import llm_runner  # noqa: E402
from test_pipeline import ANSWER, row  # noqa: E402

USAGE = {'anthropic': {'usage': {'input_tokens': 2000, 'output_tokens': 600}},
         'openai': {'usage': {'input_tokens': 1000, 'output_tokens': 100}},
         'gemini': {'usageMetadata': {'promptTokenCount': 900, 'candidatesTokenCount': 150, 'thoughtsTokenCount': 500}}}


def answer(provider):
    text = json.dumps(ANSWER)
    if provider == 'anthropic':
        raw = {'model': 'claude-opus-5-5', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': text}]}
    elif provider == 'openai':
        raw = {'model': 'gpt-6.2-astra', 'status': 'completed',
               'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}]}
    else:
        raw = {'modelVersion': 'gemini-3.8-flash', 'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': text}]}}]}
    raw.update(USAGE[provider])
    return raw


class FakeBatchAPI:
    """Imitates each provider's batch endpoints closely enough to drive llm_runner.run_batch."""

    def __init__(self, provider, finish_after=0):
        self.provider, self.finish_after = provider, finish_after
        self.batches, self.polls, self.files = {}, 0, {}

    def __call__(self, method, url, headers, body=None):
        p = self.provider
        if method == 'POST' and url.endswith('/v1/files'):
            data = body.split(b'\r\n\r\n', 2)[2].rsplit(b'\r\n--', 1)[0]
            fid = 'file-%d' % len(self.files)
            self.files[fid] = data
            return json.dumps({'id': fid}).encode()
        if method == 'POST':
            payload = json.loads(body)
            bid = 'b%d' % len(self.batches)
            if p == 'anthropic':
                ids = [r['custom_id'] for r in payload['requests']]
            elif p == 'openai':
                ids = [json.loads(line)['custom_id'] for line in self.files[payload['input_file_id']].decode().splitlines()]
            else:
                ids = [r['metadata']['key'] for r in payload['batch']['input_config']['requests']['requests']]
                bid = 'batches/' + bid
            self.batches[bid] = ids
            return json.dumps({'id': bid, 'name': bid}).encode()
        if '/files/' in url and url.endswith('/content'):
            bid = url.split('/files/')[1].split('/')[0].replace('out-', '')
            return ''.join(json.dumps({'custom_id': i, 'response': {'status_code': 200, 'body': answer(p)}}) + '\n'
                           for i in self.batches[bid]).encode()
        if url.endswith('/results'):
            bid = url.split('/batches/')[1].split('/')[0]
            return ''.join(json.dumps({'custom_id': i, 'result': {'type': 'succeeded', 'message': answer(p)}}) + '\n'
                           for i in self.batches[bid]).encode()
        # status poll
        self.polls += 1
        done = self.polls > self.finish_after
        bid = url.split('/v1beta/')[1] if p == 'gemini' else url.rsplit('/', 1)[1]
        if p == 'anthropic':
            return json.dumps({'id': bid, 'processing_status': 'ended' if done else 'in_progress',
                               'results_url': 'https://api.anthropic.com/v1/messages/batches/' + bid + '/results'}).encode()
        if p == 'openai':
            return json.dumps({'id': bid, 'status': 'completed' if done else 'in_progress',
                               'output_file_id': 'out-' + bid}).encode()
        info = {'name': bid, 'done': done}
        if done:  # no metadata keys echoed: results must be matched by order
            info['response'] = {'inlinedResponses': {'inlinedResponses': [{'response': answer(p)} for _ in self.batches[bid]]}}
        return json.dumps(info).encode()


class Ledger(unittest.TestCase):
    def test_costs_from_reported_tokens(self):
        config = llm_runner.load_config()
        with tempfile.TemporaryDirectory() as tmp:
            opus = budget.Ledger(tmp, config['llms']['opus'], 90, 16000)
            self.assertAlmostEqual(opus.cost(answer('anthropic')), 2000 * 4e-6 + 600 * 20e-6)
            self.assertAlmostEqual(opus.cost(answer('anthropic'), batch=True), (2000 * 4e-6 + 600 * 20e-6) / 2)
            gem = budget.Ledger(tmp, config['llms']['gemini'], 90, 16000)
            self.assertAlmostEqual(gem.cost(answer('gemini')), 900 * 1.5e-6 + 650 * 7.5e-6)

    def test_reservation_refused_past_cap_and_persisted(self):
        config = llm_runner.load_config()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = budget.Ledger(tmp, config['llms']['gpt'], 1.0, 16000)
            ledger.reserve(0.7)
            with self.assertRaises(budget.BudgetExceeded):
                ledger.reserve(0.4)
            ledger.settle(0.7, 0.25)
            self.assertAlmostEqual(budget.Ledger(tmp, config['llms']['gpt'], 1.0, 16000).spent, 0.25)


class SyncCap(unittest.TestCase):
    def test_run_stops_at_cap_and_resumes(self):
        config = llm_runner.load_config()
        rows = [dict(row(i), attack="1'%d" % i) for i in range(10)]
        calls = []

        def transport(llm, request):
            calls.append(1)
            return answer('openai'), 1

        with tempfile.TemporaryDirectory() as tmp:
            # Worst case per GPT call is about 16000 * $40/M = $0.64 plus input; each real call costs $0.012.
            # Under a $0.75 cap a few calls fit before spent + worst case passes the cap.
            m = llm_runner.run('gpt', config, rows, tmp, workers=1, transport=transport, cap=0.75)
            self.assertGreater(m['outcomes'].get('budget_stop', 0), 0)
            self.assertGreater(m['outcomes'].get('ok', 0), 0)
            self.assertLessEqual(m['spend_usd'], 0.75)
            first = len(calls)
            m2 = llm_runner.run('gpt', config, rows, tmp, workers=1, transport=transport, cap=100.0)
            self.assertEqual(m2['outcomes'], {'ok': 10})
            self.assertEqual(len(calls), 10)  # cached answers are not paid for twice
            self.assertGreater(first, 0)


class Batch(unittest.TestCase):
    def setUp(self):
        self.config = llm_runner.load_config()
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in ('CALM_ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'GEMINI_API_KEY')}
        for k in self.env:
            os.environ[k] = 'test-key'

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_each_provider_batch_round_trip(self):
        rows = [dict(row(i), attack="1'%d" % i) for i in range(6)] + [dict(row(99), attack="1'0")]
        for key, provider in (('opus', 'anthropic'), ('gpt', 'openai'), ('gemini', 'gemini')):
            api = FakeBatchAPI(provider, finish_after=1)
            m = llm_runner.run_batch(key, self.config, rows, self.tmp.name, api=api, sleep=lambda s: None)
            self.assertEqual(m['outcomes'], {'ok': 7}, key)
            self.assertEqual(sum(len(v) for v in api.batches.values()), 6, key)  # duplicate alert shares one request
            self.assertGreater(m['spend_usd'], 0)
            spend = json.loads((Path(self.tmp.name) / key / 'spend.json').read_text())
            self.assertAlmostEqual(spend['spent_usd'], m['spend_usd'], places=3)

    def test_waves_respect_cap(self):
        rows = [dict(row(i), attack="1'%d" % i) for i in range(20)]
        api = FakeBatchAPI('anthropic')
        # Worst case per Opus batch request is about 16000 * $10/M = $0.16, so $1 fits at most 6 at a time.
        m = llm_runner.run_batch('opus', self.config, rows, self.tmp.name, cap=1.0, api=api, sleep=lambda s: None)
        self.assertLessEqual(m['spend_usd'], 1.0)
        self.assertGreater(len(api.batches), 1)                 # more than one wave
        self.assertTrue(all(len(v) <= 6 for v in api.batches.values()))
        self.assertEqual(m['outcomes'].get('ok', 0) + m['outcomes'].get('budget_stop', 0), 20)

    def test_no_wait_then_resume(self):
        rows = [dict(row(i), attack="1'%d" % i) for i in range(3)]
        api = FakeBatchAPI('openai', finish_after=1)
        m = llm_runner.run_batch('gpt', self.config, rows, self.tmp.name, wait=False, api=api, sleep=lambda s: None)
        self.assertEqual(m['outcomes'], {'batch_pending': 3})
        m = llm_runner.run_batch('gpt', self.config, rows, self.tmp.name, api=api, sleep=lambda s: None)
        self.assertEqual(m['outcomes'], {'ok': 3})
        self.assertEqual(len(api.batches), 1)  # resumed, not resubmitted


if __name__ == '__main__':
    unittest.main()
