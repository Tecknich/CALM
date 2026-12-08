"""Offline tests: no network, no keys. Run: python3 -I -m unittest discover -s pipeline/tests"""
import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CALM = HERE.parent
sys.path.insert(0, str(HERE))
import gbdt  # noqa: E402
import llm_runner  # noqa: E402
import train_per_llm  # noqa: E402


def row(i, app='benchmark', label='TP', tier='A', group=None, sql_error=True):
    body = 'You have an error in your SQL syntax' if sql_error else 'ok'
    return {'record_id': 'r%05d' % i, 'app': app, 'group_id': group or (app + '-g' + str(i % 6)), 'label': label,
            'label_tier': tier, 'cwe_class': 'sqli', 'alert': 'SQL Injection', 'method': 'GET', 'param': 'id',
            'attack': "1'", 'evidence': 'SQL syntax' if sql_error else '', 'quality': 'reference_consistent', 'issues': [],
            'request_header': "GET http://t/wavsep/active/SQL-Injection/SInjection-FalsePositives-GET/Case1.jsp?id=1' HTTP/1.1\r\n"
                              'Cookie: security=impossible; PHPSESSID=abc\r\n',
            'request_body': '', 'response_header': 'HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/html\r\n',
            'response_body': body + ' Security Level: <em>low</em> BenchmarkTest00042'}


ANSWER = {'verdict': 'FALSE_POSITIVE', 'confidence': 0.8, 'explanation': 'x', 'evidence': ['e']}


def anthropic_ok(llm, request):
    return {'model': 'claude-opus-5-5', 'stop_reason': 'end_turn', 'usage': {'output_tokens': 5},
            'content': [{'type': 'thinking', 'thinking': ''}, {'type': 'text', 'text': json.dumps(ANSWER)}]}, 1


def openai_ok(llm, request):
    return {'model': 'gpt-6.2-astra', 'status': 'completed', 'usage': {},
            'output': [{'type': 'reasoning'}, {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(ANSWER)}]}]}, 1


def gemini_ok(llm, request):
    return {'modelVersion': 'gemini-3.8-flash', 'usageMetadata': {},
            'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': 'thinking', 'thought': True},
                                                                         {'text': json.dumps(ANSWER)}]}}]}, 1


class Originals(unittest.TestCase):
    def test_original_harness_unchanged(self):
        sums = json.loads((CALM / 'SHA256SUMS.json').read_text())
        for rel in ('app/engine/prototype/live_triage.py', 'app/engine/prototype/prompt.txt',
                    'app/engine/prototype/prototype_core.py', 'app/engine/prototype/phase2.py',
                    'app/engine/prototype/data/model.json', 'app/engine/providers.py'):
            self.assertEqual(hashlib.sha256((CALM / rel).read_bytes()).hexdigest(), sums[rel], rel)

    def test_prompt_copy_is_verbatim(self):
        self.assertEqual((HERE / 'prompt.txt').read_bytes(), (CALM / 'app/engine/prototype/prompt.txt').read_bytes())


class Redaction(unittest.TestCase):
    def test_answer_keys_hidden(self):
        text = llm_runner.user_payload(row(1))
        for leak in ('FalsePositives', 'impossible', 'BenchmarkTest00042', '<em>low</em>', 'abc'):
            self.assertNotIn(leak, text, leak)
        for leak in ('label', 'app', 'group_id', 'record_id', 'tier'):
            self.assertNotIn('"' + leak + '"', text)


class Providers(unittest.TestCase):
    def setUp(self):
        self.config = llm_runner.load_config()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_request_shapes(self):
        text = llm_runner.user_payload(row(1))
        a = llm_runner.build_request(self.config['llms']['opus'], self.config, text)
        self.assertEqual(a['model'], 'claude-opus-5-5')
        self.assertNotIn('temperature', a)
        self.assertNotIn('thinking', a)
        self.assertEqual(a['output_config']['format']['type'], 'json_schema')
        o = llm_runner.build_request(self.config['llms']['gpt'], self.config, text)
        self.assertEqual(o['model'], 'gpt-6.2-astra')
        self.assertTrue(o['text']['format']['strict'])
        g = llm_runner.build_request(self.config['llms']['gemini'], self.config, text)
        self.assertIn('responseJsonSchema', g['generationConfig'])
        self.assertNotIn('responseFormat', g['generationConfig'])
        self.assertTrue(llm_runner.endpoint(self.config['llms']['gemini']).endswith('gemini-3.8-flash:generateContent'))

    def test_each_provider_parses_and_caches(self):
        rows = [row(1), row(2)]
        for key, transport in (('opus', anthropic_ok), ('gpt', openai_ok), ('gemini', gemini_ok)):
            calls = []

            def counted(llm, request, transport=transport):
                calls.append(1)
                return transport(llm, request)
            m = llm_runner.run(key, self.config, rows, self.tmp.name, workers=2, transport=counted)
            self.assertEqual(m['outcomes'], {'ok': 2}, key)
            first = len(calls)
            llm_runner.run(key, self.config, rows, self.tmp.name, workers=2, transport=counted)
            self.assertEqual(len(calls), first, key + ' rerun should be served from cache')
            lines = (Path(self.tmp.name) / key / 'predictions.jsonl').read_text().splitlines()
            self.assertEqual(json.loads(lines[0])['verdict'], 'FALSE_POSITIVE')

    def test_refusal_and_incomplete_are_recorded(self):
        cases = [
            ('opus', {'stop_reason': 'refusal', 'stop_details': {'category': 'cyber'}, 'content': []}, 'refusal'),
            ('opus', {'stop_reason': 'max_tokens', 'content': []}, 'incomplete'),
            ('gpt', {'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'refusal', 'refusal': 'no'}]}]}, 'refusal'),
            ('gpt', {'status': 'incomplete', 'incomplete_details': {'reason': 'max_output_tokens'}, 'output': []}, 'incomplete'),
            ('gemini', {'promptFeedback': {'blockReason': 'SAFETY'}}, 'refusal'),
            ('gemini', {'candidates': [{'finishReason': 'MAX_TOKENS', 'content': {'parts': []}}]}, 'incomplete'),
            ('opus', {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': '{"verdict":"MAYBE"}'}]}, 'invalid'),
        ]
        for n, (key, raw, outcome) in enumerate(cases):
            out = Path(self.tmp.name) / str(n)
            m = llm_runner.run(key, self.config, [row(n)], out, transport=lambda llm, req, raw=raw: (raw, 1))
            self.assertEqual(m['outcomes'], {outcome: 1}, (key, outcome))

    def test_check_uses_full_parse_path(self):
        self.assertEqual(llm_runner.check('gemini', self.config, transport=gemini_ok)['actual_model'], 'gemini-3.8-flash')

    def test_missing_key_is_reported_not_crashing(self):
        llm = dict(self.config['llms']['opus'], key_env='CALM_TEST_UNSET_KEY')
        with self.assertRaises(llm_runner.CallError):
            llm_runner.headers(llm)


class Boosting(unittest.TestCase):
    def test_learns_and_calibrates(self):
        rng = random.Random(1)
        X, y = [], []
        for _ in range(800):
            a, b = rng.random(), rng.random()
            X.append([a, b])
            y.append(1 if rng.random() < (0.9 if a > 0.5 else 0.15) else 0)
        model = gbdt.fit(X, y, [1.0] * len(X), n_trees=40, max_depth=2)
        p = [gbdt.raw_score(model, x) for x in X]
        self.assertGreater(gbdt.auroc(p, y), 0.8)
        iso = gbdt.fit_isotonic(p, y, [1.0] * len(p))
        self.assertTrue(all(b >= a for a, b in zip(iso['y'], iso['y'][1:])))

    def test_phase2_reads_exported_trees(self):
        sys.path.insert(0, str(CALM / 'app/engine/prototype'))
        from phase2 import predict
        model = gbdt.fit([[0.0], [1.0], [0.0], [1.0]], [0, 1, 0, 1], [1.0] * 4, n_trees=5, min_leaf_weight=0.1)
        self.assertAlmostEqual(predict(model, [1.0])['score_tp'], gbdt.raw_score(model, [1.0]))


class Training(unittest.TestCase):
    def test_end_to_end_per_llm(self):
        rng = random.Random(3)
        rows, preds = [], {}
        apps = [('benchmark', 'A'), ('wavsep', 'A'), ('dvwa', 'B'), ('juiceshop', 'C')]
        i = 0
        for app, tier in apps:
            for _ in range(60):
                label = 'TP' if rng.random() < 0.5 else 'FP'
                if app == 'juiceshop':
                    label = 'TP'
                sql = rng.random() < (0.8 if label == 'TP' else 0.3)
                r = row(i, app=app, label=label, tier=tier, sql_error=sql)
                rows.append(r)
                verdict = 'TRUE_POSITIVE' if (label == 'TP') == (rng.random() < 0.85) else 'FALSE_POSITIVE'
                preds[r['record_id']] = {'record_id': r['record_id'], 'outcome': 'ok', 'verdict': verdict, 'confidence': 0.7}
                i += 1
        train_per_llm.PARAMS.update(n_trees=20)
        with tempfile.TemporaryDirectory() as tmp:
            rows_path = Path(tmp) / 'rows.jsonl'
            rows_path.write_text('\n'.join(json.dumps(r) for r in rows))
            for key in ('opus', 'gpt', 'gemini'):
                (Path(tmp) / 'llm' / key).mkdir(parents=True)
                (Path(tmp) / 'llm' / key / 'predictions.jsonl').write_text('\n'.join(json.dumps(p) for p in preds.values()))
            train_per_llm.main(['--rows', str(rows_path), '--predictions', str(Path(tmp) / 'llm'), '--out', str(Path(tmp) / 'models')])
            for name in ('baseline', 'opus', 'gpt', 'gemini'):
                model = json.loads((Path(tmp) / 'models' / name / 'model.json').read_text())
                report = json.loads((Path(tmp) / 'models' / name / 'report.json').read_text())
                self.assertTrue(model['score_is_calibrated'])
                self.assertNotIn('juiceshop', model['training_apps'])
                self.assertIn('wavsep', report['leave_one_app_out'])
            self.assertEqual(json.loads((Path(tmp) / 'models' / 'opus' / 'model.json').read_text())['llm_model'], 'claude-opus-5-5')
            opus = json.loads((Path(tmp) / 'models' / 'opus' / 'report.json').read_text())['leave_one_app_out']['wavsep']['overall']
            base = json.loads((Path(tmp) / 'models' / 'baseline' / 'report.json').read_text())['leave_one_app_out']['wavsep']['overall']
            self.assertGreater(opus['auroc'], base['auroc'])  # the synthetic LLM signal is informative


if __name__ == '__main__':
    unittest.main()
