"""Offline tests for labeler.py. Run: python3 -I -m unittest discover -s pipeline/tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
class Labeling(unittest.TestCase):
    def setUp(self):
        import labeler
        self.L = labeler
        self.ctx = {'benchmark': {'BenchmarkTest00008': ('sqli', True), 'BenchmarkTest00009': ('sqli', False),
                                  'BenchmarkTest00010': ('xss', False)},
                    'bwapp': labeler.bwapp_pages('SQL Injection (GET/Search),sqli_1.php\n')}

    def lab(self, scan, url, cls, method='GET'):
        return self.L.label(scan, url, method, cls, self.ctx)[0]

    def test_rules(self):
        b = 'https://h:8443/benchmark/sqli-00/BenchmarkTest%s'
        self.assertEqual(self.lab('benchmark', b % '00008', 'sqli'), 'TP')
        self.assertEqual(self.lab('benchmark', b % '00009', 'sqli'), 'FP')
        self.assertEqual(self.lab('benchmark', 'https://h:8443/benchmark/xss-00/BenchmarkTest00010', 'sqli'), 'FP')
        self.assertEqual(self.lab('benchmark', 'https://h:8443/benchmark/xss-00/BenchmarkTest00010', 'cookie'), 'UNLABELED')
        self.assertEqual(self.lab('dvwa-impossible', 'http://dvwa/vulnerabilities/upload/', 'sqli'), 'FP')
        self.assertEqual(self.lab('dvwa-low', 'http://dvwa/vulnerabilities/upload/', 'sqli'), 'UNLABELED')
        self.assertEqual(self.lab('benchmark', b % '00008', None), 'UNLABELED')
        w = 'http://wavsep:8080/wavsep/active/SQL-Injection/%s/Case1.jsp'
        self.assertEqual(self.lab('wavsep', w % 'SInjection-FalsePositives-GET', 'sqli'), 'FP')
        self.assertEqual(self.lab('wavsep', w % 'SInjection-Detection-Evaluation-GET-200Error', 'sqli'), 'TP')
        u = w % 'SInjection-Detection-Evaluation-GET-200Error'
        echo = self.L.label('wavsep', u, 'GET', 'xss', self.ctx, '<b>x</b>', 'near <b>x</b>', 'Content-Type: text/html')
        self.assertEqual(echo[:3], ('TP', 'B', 'wavsep-reflected-xss-off-folder'))
        self.assertEqual(self.L.label('wavsep', u, 'GET', 'xss', self.ctx, '<b>x</b>', 'near &lt;b&gt;', 'Content-Type: text/html')[0], 'FP')
        self.assertEqual(self.lab('wavsep', 'http://wavsep:8080/wavsep/active/Unvalidated-Redirect/Redirect-Detection-Evaluation-GET-302Redirect/C.jsp', 'path'), 'FP')
        self.assertEqual(self.lab('dvwa-low', 'http://dvwa/vulnerabilities/sqli/?id=1', 'sqli'), 'TP')
        self.assertEqual(self.lab('dvwa-impossible', 'http://dvwa/vulnerabilities/sqli/?id=1', 'sqli'), 'FP')
        self.assertEqual(self.lab('dvwa-high', 'http://dvwa/vulnerabilities/sqli/?id=1', 'sqli'), 'UNLABELED')
        self.assertEqual(self.lab('vampi-vuln', 'http://vampi-vuln:5000/users/v1/name1', 'sqli'), 'TP')
        self.assertEqual(self.lab('vampi-secure', 'http://vampi-secure:5000/users/v1/name1', 'sqli'), 'FP')
        self.assertEqual(self.lab('vampi-vuln', 'http://vampi-vuln:5000/users/v1/login', 'sqli'), 'UNLABELED')
        self.assertEqual(self.lab('bwapp-0', 'http://bwapp/sqli_1.php?title=a', 'sqli'), 'TP')
        self.assertEqual(self.lab('bwapp-2', 'http://bwapp/sqli_1.php?title=a', 'sqli'), 'UNLABELED')
        self.assertEqual(self.lab('juiceshop', 'http://juiceshop:3000/rest/products/search?q=1', 'sqli'), 'UNLABELED')


class Evidence(unittest.TestCase):
    def row(self, **kw):
        r = {'app': 'bwapp', 'app_variant': '1', 'cwe_class': 'xss', 'alert': 'Cross Site Scripting (Reflected)', 'url': 'http://bwapp/x.php',
             'param': 'q', 'attack': '<b>1</b>', 'evidence': '', 'confidence': 2, 'response_header': 'Content-Type: text/html',
             'response_body': 'hi <b>1</b>', 'label': 'UNLABELED', 'label_rule': 'out-of-scope', 'label_tier': None}
        r.update(kw)
        return r

    def test_evidence(self):
        import labeler as L
        self.assertEqual(L.evidence_label(self.row()), ('TP', 'xss-reflected-unescaped-html'))
        self.assertIsNone(L.evidence_label(self.row(response_body='hi &lt;b&gt;')))
        self.assertIsNone(L.evidence_label(self.row(alert='Cross Site Scripting Weakness (Reflected in JSON Response)', response_header='Content-Type: application/json')))
        self.assertEqual(L.evidence_label(self.row(response_header='Content-Type: application/json\r\nX-Content-Type-Options: nosniff'))[1], 'xss-non-html-nosniff')
        self.assertEqual(L.evidence_label(self.row(app='mutillidae', cwe_class='redirect', alert='External Redirect', param='host', url='http://mutillidae/p', evidence='evil.owasp.org', response_header='HTTP/1.1 302 Found\r\nLocation: https://evil.owasp.org/p'))[1], 'redirect-host-reflected-in-location')
        self.assertIsNone(L.evidence_label(self.row(response_header='Content-Type: text/xml')))
        self.assertEqual(L.evidence_label(self.row(attack='\uff1cimg\uff1e', response_body='\uff1cimg\uff1e')), None)
        self.assertEqual(L.evidence_label(self.row(cwe_class='sqli', alert='SQL Injection', attack="'", response_body='You have an error in your SQL syntax'))[0], 'TP')
        self.assertEqual(L.evidence_label(self.row(cwe_class='sqli', alert='SQL Injection', param='host'))[0], 'FP')
        self.assertEqual(L.evidence_label(self.row(app='crapi', cwe_class='sqli', url='http://crapi-web/workshop/api/shop/apply_coupon', param='coupon_code'))[0], 'TP')
        self.assertEqual(L.evidence_label(self.row(cwe_class='path', alert='Path Traversal', attack='/etc/passwd', response_body='root:x:0:0:'))[0], 'TP')
        self.assertEqual(L.evidence_label(self.row(cwe_class='path', alert='Path Traversal', url='http://bwapp/a.php', attack='a.php', confidence=1))[0], 'FP')
        self.assertEqual(L.evidence_label(self.row(cwe_class='cookie', alert='Cookie No HttpOnly Flag', param='s', response_header='Set-Cookie: s=1; path=/'))[0], 'TP')
        self.assertIsNone(L.evidence_label(self.row(app='mutillidae', cwe_class='redirect', alert='External Redirect', param='host', url='http://mutillidae/p')))
        dv = self.row(app='dvwa', label='FP', label_rule='dvwa-impossible-off-target', label_tier='B')
        self.assertEqual(L.apply_evidence(dv)['label'], 'TP')
        self.assertEqual(dv['label_source'], 'evidence')
        self.assertEqual(L.label_source('benchmark-expected-results', 'FP'), 'answer_key')


if __name__ == '__main__':
    unittest.main()
