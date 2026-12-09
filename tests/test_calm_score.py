"""Engine tests for the CALM score: tree files, scorer, training-identical requests and the bridge route.

  python3 -I -m unittest discover -s tests
No network: provider calls go to a fake transport.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent / 'app' / 'engine'
os.environ['CALM_DATA'] = tempfile.mkdtemp(prefix='calm-test-')
os.environ.setdefault('ANTHROPIC_API_KEY', 'test-key-not-used')
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE / 'prototype'))
import bridge  # noqa: E402
import calm_llm  # noqa: E402
import calm_score  # noqa: E402

ALERT = {'contract': 'calm-zap/1', 'session_id': 'test',
         'alert': {'id': '7', 'pluginId': '40018', 'cweid': '89', 'alert': 'SQL Injection', 'url': 'http://t.example/item?id=1',
                   'method': 'GET', 'param': 'id', 'attack': "1'", 'evidence': 'You have an error in your SQL syntax',
                   'messageId': '1', 'risk': 3, 'confidence': 2},
         'messages': [{'id': '1', 'requestHeader': "GET http://t.example/item?id=1%27 HTTP/1.1\r\nHost: t.example\r\n",
                       'requestBody': '', 'responseHeader': 'HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/html\r\n',
                       'responseBody': '<p>You have an error in your SQL syntax near 1\'</p>'}],
         'provenance': {'chain_complete': False}}


def anthropic_answer(verdict, confidence):
    text = json.dumps({'verdict': verdict, 'confidence': confidence, 'explanation': 'x', 'evidence': []})
    return {'model': 'claude-opus-5-5', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': text}]}


class Trees(unittest.TestCase):
    def test_three_trees_opus_default(self):
        self.assertEqual(set(bridge.TREES), {'opus', 'gpt', 'gemini'})
        self.assertFalse(bridge.TREES['opus']['experimental'])
        self.assertTrue(bridge.TREES['gpt']['experimental'] and bridge.TREES['gemini']['experimental'])
        self.assertEqual(bridge.trees_health()['default'], 'opus')

    def test_monotone_in_llm_confidence(self):
        # More confident FALSE_POSITIVE never raises P(TP); more confident TRUE_POSITIVE never lowers it.
        f = bridge.finding(ALERT)
        for tree in bridge.TREES.values():
            ps = [calm_score.probability(tree, calm_score.vector(tree, calm_score.feature_values(
                f, {'verdict': 'FALSE_POSITIVE' if s < 0 else 'TRUE_POSITIVE', 'confidence': abs(s)})))
                for s in [-1, -0.9, -0.5, -0.1, 0.1, 0.5, 0.9, 1]]
            self.assertEqual(ps, sorted(ps), tree['llm'])
            self.assertTrue(all(0 <= p <= 1 for p in ps))

    def test_model_matching(self):
        self.assertEqual(calm_score.for_model(bridge.TREES, 'claude-opus-5-5')['llm'], 'opus')
        self.assertEqual(calm_score.for_model(bridge.TREES, 'claude-opus-5-5-20261101')['llm'], 'opus')
        self.assertIsNone(calm_score.for_model(bridge.TREES, 'claude-sonnet-5-5'))
        self.assertIsNone(calm_score.for_model(bridge.TREES, 'claude-opus-5-55'))
        s = calm_score.score(bridge.TREES, bridge.finding(ALERT), {'verdict': 'TRUE_POSITIVE', 'confidence': 0.9}, 'gpt-4.1-2025-04-14')
        self.assertEqual(s['status'], 'no_tree_for_model')

    def test_bands(self):
        t = bridge.TREES['opus']
        self.assertEqual([calm_score.band(t, p) for p in (0.1, 0.3, 0.5, 0.7, 0.9)], ['low', 'medium', 'medium', 'medium', 'high'])


class Route(unittest.TestCase):
    def run_analyze(self, provider, model, answer, policy=None):
        d = dict(ALERT, provider=provider, model=model, analysis_route='/analyze')
        if policy:
            d['outbound_policy'] = policy
        preview = bridge.execute('/preview', d)
        self.assertTrue(preview['will_send'])
        d['preview_receipt'] = preview['preview_receipt']
        sent = []
        original = calm_llm.transport
        calm_llm.transport = lambda spec, request: (sent.append((spec, request)), answer)[1]
        try:
            return preview, bridge.execute('/analyze', d), sent
        finally:
            calm_llm.transport = original

    def test_opus_scored(self):
        preview, result, sent = self.run_analyze('Anthropic', 'claude-opus-5-5', anthropic_answer('TRUE_POSITIVE', 0.95))
        self.assertEqual(preview['calm_tree']['llm'], 'opus')
        self.assertEqual(sent[0][1]['output_config']['effort'], 'high')
        self.assertEqual(sent[0][1]['max_tokens'], 16000)
        payload = json.loads(sent[0][1]['messages'][0]['content'])
        self.assertEqual((payload['quality'], payload['issues']), ('reference_consistent', []))
        self.assertEqual(result['calm_score']['status'], 'scored')
        self.assertEqual(result['calm_score']['band'], 'high')
        self.assertEqual(result['verdict'], 'TRUE_POSITIVE')
        _, low, _ = self.run_analyze('Anthropic', 'claude-opus-5-5', anthropic_answer('FALSE_POSITIVE', 0.95))
        self.assertEqual(low['calm_score']['band'], 'low')
        self.assertLess(low['calm_score']['p_true_positive'], result['calm_score']['p_true_positive'])

    def test_omitted_fields_not_scored(self):
        _, result, _ = self.run_analyze('Anthropic', 'claude-opus-5-5', anthropic_answer('TRUE_POSITIVE', 0.9),
                                        policy={'omit': ['trigger.responseBody']})
        self.assertEqual(result['calm_score']['status'], 'not_comparable')
        self.assertEqual(result['verdict'], 'UNCERTAIN')

    def test_gemini_experimental(self):
        os.environ['GEMINI_API_KEY'] = 'test'
        text = json.dumps({'verdict': 'FALSE_POSITIVE', 'confidence': 0.8, 'explanation': 'x', 'evidence': []})
        answer = {'modelVersion': 'gemini-3.8-flash', 'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': text}]}}]}
        _, result, sent = self.run_analyze('Gemini', 'gemini-3.8-flash', answer)
        self.assertIn('responseJsonSchema', sent[0][1]['generationConfig'])
        self.assertEqual(result['calm_score']['status'], 'scored')
        self.assertTrue(result['calm_score']['experimental'])

    def test_refusal_is_provider_error(self):
        with self.assertRaises(bridge.ProviderError):
            self.run_analyze('Anthropic', 'claude-opus-5-5', {'stop_reason': 'refusal', 'content': []})

    def test_health_and_self_check_paths(self):
        h = bridge.execute('/health', {})
        self.assertEqual(h['provider'], 'Anthropic')
        self.assertEqual(h['model'], 'claude-opus-5-5')
        self.assertEqual([t['llm'] for t in h['calm_score']['trees']], ['gemini', 'gpt', 'opus'])
        local = bridge.execute('/classify', ALERT)  # local no-LLM classifier: tests/test_calm_fallback.py
        self.assertIn('score_tp', local)
        self.assertEqual(local['calm_score']['model'], 'calm-extra-trees-528-v1')


if __name__ == '__main__':
    unittest.main()
