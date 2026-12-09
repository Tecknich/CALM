"""Engine tests for the no-LLM fallback (app/engine/calm_fallback): pinned files, scoring, gates and the bridge routes.

  python3 -I -m unittest discover -s tests
"""
import copy
import hashlib
import json
import os
import shutil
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
import calm_fallback  # noqa: E402

# The teammate's payload-manifest.json (CALM-Local-Model-528-Installer-v2.1): these files must stay byte-identical.
REVIEWED = {'features_v2.py': '185c90196f908e519c1dac053642bca383607dc3d47136031354524f94c78767',
            'predict_candidate.py': '24a34d383350056630744774330e8d4c3111becc805d55ce518017c3cb58f23b',
            'model.json': '27367fd64203520ab463f7c77444e025f4638dbcd91c6f978f7db9b382e0977d'}
PROTOTYPE_MODEL_SHA = 'e7f24b8636add541c9d0d744edcc591b6079af8e9622dbe3ffd8329808e1ebe5'


def alert(attack, body, status='200 OK', mime='text/html', evidence=None):
    return {'contract': 'calm-zap/1', 'session_id': 'test',
            'alert': {'id': '9', 'pluginId': '40012', 'cweid': '79', 'alert': 'Cross Site Scripting (Reflected)',
                      'url': 'http://t.example/s?q=1', 'method': 'GET', 'param': 'q', 'attack': attack,
                      'evidence': attack if evidence is None else evidence, 'messageId': '1', 'risk': 3, 'confidence': 2},
            'messages': [{'id': '1', 'requestHeader': 'GET http://t.example/s?q=' + attack + ' HTTP/1.1\r\nHost: t.example\r\n',
                          'requestBody': '', 'responseHeader': 'HTTP/1.1 %s\r\nContent-Type: %s\r\n' % (status, mime),
                          'responseBody': body}],
            'provenance': {'chain_complete': False}}


REFLECTED = alert('<script>alert(1);</script>', '<html><body><p>Results for <script>alert(1);</script></p></body></html>')
ESCAPED = alert('<script>alert(1);</script>', '<html><body><p>Results for &lt;script&gt;alert(1);&lt;/script&gt;</p></body></html>',
                evidence='')


class Files(unittest.TestCase):
    def test_reviewed_bytes(self):
        for name, sha in REVIEWED.items():
            self.assertEqual(hashlib.sha256((ENGINE / 'calm_fallback' / name).read_bytes()).hexdigest(), sha, name)
            self.assertEqual(bridge.FALLBACK['sha256'][name], sha)

    def test_prototype_model_untouched(self):
        self.assertEqual(hashlib.sha256((ENGINE / 'prototype' / 'data' / 'model.json').read_bytes()).hexdigest(), PROTOTYPE_MODEL_SHA)

    def test_tampered_model_refused(self):
        d = Path(tempfile.mkdtemp())
        for p in (ENGINE / 'calm_fallback').iterdir():
            if p.is_file():
                shutil.copy(p, d / p.name)
        (d / 'model.json').write_text((d / 'model.json').read_text().replace('"threshold": 0.5', '"threshold": 0.4'))
        with self.assertRaises(ValueError):
            calm_fallback.load(d)


class Scoring(unittest.TestCase):
    def test_reflected_higher_than_escaped(self):
        hi = calm_fallback.classify(bridge.FALLBACK, bridge.finding(REFLECTED))
        lo = calm_fallback.classify(bridge.FALLBACK, bridge.finding(ESCAPED))
        self.assertEqual(hi['calm_score']['status'], 'scored')
        self.assertGreater(hi['calm_score']['p_true_positive'], lo['calm_score']['p_true_positive'])
        for r in (hi, lo):
            self.assertEqual(r['verdict'], calm_fallback.VERDICT[r['calm_score']['band']])
            self.assertTrue(r['calm_score']['experimental'])

    def test_same_as_teammate_predictor(self):
        from calm_fallback.predict_candidate import predict
        f = bridge.finding(REFLECTED)
        theirs = predict(bridge.FALLBACK['model'], {'attack': f['attack'], 'evidence': f['evidence'], 'trigger': f['trigger']})
        self.assertAlmostEqual(calm_fallback.classify(bridge.FALLBACK, f)['score_tp'], theirs['score_tp'], places=6)

    def test_missing_response_not_scored(self):
        a = copy.deepcopy(REFLECTED)
        a['messages'][0]['responseHeader'] = ''
        r = calm_fallback.classify(bridge.FALLBACK, bridge.finding(a))
        self.assertEqual((r['verdict'], r['calm_score']['status']), ('UNCERTAIN', 'insufficient_evidence'))

    def test_missing_trigger_not_scored(self):
        a = copy.deepcopy(REFLECTED)
        a['alert']['messageId'] = '404'
        r = calm_fallback.classify(bridge.FALLBACK, bridge.finding(a))
        self.assertEqual(r['calm_score']['status'], 'insufficient_evidence')


class Route(unittest.TestCase):
    def test_classify(self):
        r = bridge.execute('/classify', REFLECTED)
        self.assertEqual(r['calm_score']['status'], 'scored')
        self.assertEqual(r['classifier_sha256'], REVIEWED['model.json'])
        self.assertIn(r['calm_score']['band'], ('low', 'medium', 'high'))

    def test_health(self):
        self.assertEqual(bridge.execute('/health', {})['no_llm_classifier']['model'], 'calm-extra-trees-528-v1')

    def test_prototype_switch(self):
        saved = bridge.FALLBACK
        bridge.FALLBACK = None
        try:
            r = bridge.execute('/classify', REFLECTED)
        finally:
            bridge.FALLBACK = saved
        self.assertNotIn('calm_score', r)
        self.assertEqual(r['status'], 'EXPLORATORY_ENGINEERING_ONLY')


class Hybrid(unittest.TestCase):
    """With a CALM tree, /hybrid's verdict follows the tree's band and no no-LLM classifier votes."""
    def run_hybrid(self, verdict, confidence):
        import calm_llm
        d = dict(REFLECTED, provider='Anthropic', model='claude-opus-5-5', analysis_route='/hybrid')
        d['preview_receipt'] = bridge.execute('/preview', d)['preview_receipt']
        text = json.dumps({'verdict': verdict, 'confidence': confidence, 'explanation': 'x', 'evidence': []})
        answer = {'model': 'claude-opus-5-5', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': text}]}
        original = calm_llm.transport
        calm_llm.transport = lambda spec, request: answer
        try:
            return bridge.execute('/hybrid', d)
        finally:
            calm_llm.transport = original

    def test_verdict_follows_tree(self):
        for verdict in ('TRUE_POSITIVE', 'FALSE_POSITIVE'):
            r = self.run_hybrid(verdict, 0.95)
            self.assertEqual(r['calm_score']['llm'], 'opus')
            self.assertEqual(r['verdict'], calm_fallback.VERDICT[r['calm_score']['band']])
            self.assertIsNone(r['phase2'])
            self.assertIsNone(r['classifier_sha256'])
        self.assertEqual(self.run_hybrid('TRUE_POSITIVE', 0.95)['verdict'], 'TRUE_POSITIVE')
        self.assertEqual(self.run_hybrid('FALSE_POSITIVE', 0.95)['verdict'], 'FALSE_POSITIVE')


if __name__ == '__main__':
    unittest.main()
