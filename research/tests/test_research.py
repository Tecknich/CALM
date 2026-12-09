"""Offline tests on synthetic rows: no scans, no network. Run: python3 -I -m unittest discover -s research/tests"""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

RESEARCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RESEARCH / 'calm_research'))
import features as F  # noqa: E402


class Features(unittest.TestCase):
    def test_spec_row_fields(self):
        row = {'rule_id': '40018', 'cwe': '89', 'risk': 'High', 'confidence': 'Medium', 'method': 'GET', 'param': 'id',
               'attack': "1' AND SLEEP(5)", 'evidence': 'SQL syntax', 'other_info': 'abc',
               'request_header': "GET /x?id=1 HTTP/1.1\r\nCookie: id=1\r\n", 'request_body': '',
               'response_header': 'HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/html\r\n',
               'response_body': 'You have an error in your SQL syntax'}
        X, names = F.build([row], 'zapmeta')
        v = dict(zip(names, X[0]))
        self.assertEqual(len(X[0]), len(names))
        self.assertEqual((v['plugin_id'], v['class_sqli'], v['risk_code'], v['response_status']), (40018, 1, 3, 500))
        self.assertEqual((v['param_in_cookie'], v['attack_is_timing'], v['other_length'], v['has_sql_error']), (1, 1, 3, 1))

    def test_no_identity_features(self):
        _, names = F.build([{}], 'zapmeta')
        for banned in ('url', 'host', 'app', 'label', 'group'):
            self.assertFalse(any(banned in n for n in names), banned)


class Training(unittest.TestCase):
    def test_end_to_end_on_synthetic_rows(self):
        import train_compare as T
        rng = random.Random(1)
        rows = []
        for app in ('benchmark', 'wavsep'):
            for i in range(300):
                tp = rng.random() < 0.5
                noisy = rng.random() < 0.15
                err = tp != noisy
                rows.append({'record_id': '%s%d' % (app, i), 'app': app, 'group_id': '%s:g%d' % (app, i // 3),
                             'label': 'TP' if tp else 'FP', 'label_tier': 'A' if i % 5 else 'B', 'cwe_class': 'sqli',
                             'rule_id': '40018', 'risk': 'High', 'confidence': 'Medium', 'method': 'GET', 'param': 'id',
                             'attack': "1'", 'evidence': 'SQL syntax' if err else '', 'other': '',
                             'request_header': "GET /x?id=1' HTTP/1.1\r\n", 'request_body': '',
                             'response_header': 'HTTP/1.1 %d X\r\nContent-Type: text/html\r\n' % (500 if err else 200),
                             'response_body': 'SQL syntax error' if err else 'ok'})
        with tempfile.TemporaryDirectory() as d:
            rep = T.run(rows, 'zapmeta', ['lightgbm', 'xgboost'], d)
            self.assertTrue((Path(d) / 'reliability_zapmeta.png').exists())
        for kind in ('lightgbm', 'xgboost'):
            loao = rep['models'][kind]['leave_one_app_out']
            self.assertEqual(set(loao), {'benchmark', 'wavsep'})
            self.assertGreater(loao['wavsep']['calibrated']['auroc'], 0.75)
            kf = rep['models'][kind]['grouped_kfold']['calibrated']
            self.assertLess(kf['brier'], 0.2)


if __name__ == '__main__':
    unittest.main()
