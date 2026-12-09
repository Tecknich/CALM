"""Turn ZAP traditional-json-plus reports into labeled calm-label/1 rows.

Usage:
  labeler.py --scans <dir with one folder per scan, each holding alerts.json> \
             --benchmark-csv expectedresults-1.2.csv --out alerts-labeled.jsonl

Scan folder names carry the target and variant: benchmark, wavsep, juiceshop, webgoat, crapi,
dvwa-<level>, bwapp-<0|1|2>, mutillidae-<0|5>, vampi-<vuln|secure>.

Labels follow the dataset pipeline spec. Rules not yet backed by a reviewed lookup table
(DVWA high, bWAPP levels 1 and 2, Mutillidae, WebGoat, crAPI, Juice Shop) give UNLABELED.
Off-target injection alerts are FP on Benchmark and on DVWA at the impossible level (decided 2026-12-08).
"""
import argparse
import csv
import hashlib
import json
import re
import urllib.parse
from pathlib import Path

CWE_CLASS = {}
for cls, cwes in {'sqli': (89,), 'xss': (79, 80), 'cmdi': (78, 77), 'path': (22, 23, 98), 'ldapi': (90,),
                  'xpathi': (643,), 'cookie': (614, 1004), 'redirect': (601,)}.items():
    for c in cwes:
        CWE_CLASS[c] = cls

BENCHMARK_CATEGORY = {'sqli': 'sqli', 'xss': 'xss', 'cmdi': 'cmdi', 'pathtraver': 'path', 'ldapi': 'ldapi',
                      'xpathi': 'xpathi', 'securecookie': 'cookie'}
WAVSEP_CATEGORY = {'SQL-Injection': 'sqli', 'Reflected-XSS': 'xss', 'DOM-XSS': 'xss', 'LFI': 'path', 'RFI': 'path',
                   'Unvalidated-Redirect': 'redirect'}
DVWA_MODULE = {'sqli': 'sqli', 'sqli_blind': 'sqli', 'xss_r': 'xss', 'xss_s': 'xss', 'xss_d': 'xss', 'exec': 'cmdi',
               'fi': 'path', 'open_redirect': 'redirect'}
BWAPP_KEYWORDS = [('sql injection', 'sqli'), ('cross-site scripting', 'xss'), ('xss', 'xss'), ('os command injection', 'cmdi'),
                  ('directory traversal', 'path'), ('remote & local file inclusion', 'path'), ('ldap injection', 'ldapi'),
                  ('xml/xpath injection', 'xpathi'), ('unvalidated redirects', 'redirect')]


def bwapp_pages(bugs_txt):
    pages = {}
    for line in bugs_txt.splitlines():
        if ',' not in line:
            continue
        name, page = line.rsplit(',', 1)
        lowered = name.lower()
        for word, cls in BWAPP_KEYWORDS:
            if word in lowered:
                pages.setdefault(page.strip(), set()).add(cls)
    return pages


def load_benchmark(path):
    truth = {}
    with open(path, encoding='utf-8') as handle:
        for row in csv.reader(handle):
            if row and row[0].startswith('BenchmarkTest'):
                truth[row[0]] = (row[1], row[2].strip() == 'true')
    return truth


def label(scan, url, method, cls, context, attack='', response_body='', response_header=''):
    """Returns (label, tier, rule, group_id, ref)."""
    path = urllib.parse.urlsplit(url).path
    target, _, variant = scan.partition('-')
    if cls is None:
        return 'UNLABELED', None, 'not-modeled-class', target + ':' + path, None
    if target == 'benchmark':
        m = re.search(r'/benchmark/([a-z]+)-\d+/(BenchmarkTest\d{5})', path)
        if not m or m.group(2) not in context['benchmark']:
            return 'UNLABELED', None, 'out-of-scope', 'benchmark:other', None
        category, real = context['benchmark'][m.group(2)]
        if BENCHMARK_CATEGORY.get(category) != cls:
            if cls == 'cookie':  # cookie flags can apply to any page, so they are not off-target by construction
                return 'UNLABELED', None, 'benchmark-cross-category', 'benchmark:' + category, m.group(2)
            # Each test page has exactly one planted flaw, so an injection alert of another class is false (John, 2026-12-08).
            return 'FP', 'B', 'benchmark-off-target', 'benchmark:' + category, m.group(2)
        return ('TP' if real else 'FP'), 'A', 'benchmark-expected-results', 'benchmark:' + category, m.group(2)
    if target == 'wavsep':
        m = re.search(r'/wavsep/active/([^/]+)/([^/]+)/', path)
        if not m or m.group(1) not in WAVSEP_CATEGORY:
            return 'UNLABELED', None, 'out-of-scope', 'wavsep:other', None
        if WAVSEP_CATEGORY[m.group(1)] != cls:
            # John hand-checked 30 of these (2026-12-08) and all 30 matched this rule: the error pages echo
            # the payload unescaped into HTML, which is real XSS; other off-folder classes are false.
            html = 'text/html' in response_header.lower()
            if cls == 'xss' and attack and attack in response_body and html:
                return 'TP', 'B', 'wavsep-reflected-xss-off-folder', 'wavsep:' + m.group(2), m.group(2)
            return 'FP', 'B', 'wavsep-off-target', 'wavsep:' + m.group(2), m.group(2)
        if 'FalsePositives' in m.group(2):
            return 'FP', 'A', 'wavsep-false-positive-folder', 'wavsep:' + m.group(2), m.group(2)
        if 'Detection-Evaluation' in m.group(2):
            return 'TP', 'A', 'wavsep-detection-folder', 'wavsep:' + m.group(2), m.group(2)
        return 'UNLABELED', None, 'wavsep-unknown-folder', 'wavsep:' + m.group(2), None
    if target == 'dvwa':
        m = re.search(r'/vulnerabilities/([a-z_]+)/', path)
        if not m or DVWA_MODULE.get(m.group(1)) != cls:
            group = 'dvwa:' + (m.group(1) if m else 'other')
            if variant == 'impossible' and cls != 'cookie':
                # At the impossible level no page carries an injection flaw of another class (John, 2026-12-08).
                return 'FP', 'B', 'dvwa-impossible-off-target', group, m.group(1) if m else None
            return 'UNLABELED', None, 'out-of-scope', group, None
        group = 'dvwa:' + m.group(1)
        if variant in ('low', 'medium'):
            return 'TP', 'B', 'dvwa-level-' + variant, group, m.group(1)
        if variant == 'impossible':
            return 'FP', 'B', 'dvwa-level-impossible', group, m.group(1)
        return 'UNLABELED', None, 'dvwa-high-needs-table', group, m.group(1)
    if target == 'vampi':
        if cls == 'sqli' and method == 'GET' and re.fullmatch(r'/users/v1/(?!_debug$|login$|register$)[^/]+', path):
            return ('TP' if variant == 'vuln' else 'FP'), 'A', 'vampi-vulnerable-switch', 'vampi:/users/v1/{username}', variant
        return 'UNLABELED', None, 'vampi-not-switched', 'vampi:' + path, None
    if target == 'bwapp':
        page = path.rsplit('/', 1)[-1]
        classes = context['bwapp'].get(page, set())
        if cls not in classes:
            return 'UNLABELED', None, 'out-of-scope', 'bwapp:' + page, None
        if variant == '0':
            return 'TP', 'B', 'bwapp-level-0', 'bwapp:' + page, page
        return 'UNLABELED', None, 'bwapp-level-needs-table', 'bwapp:' + page, page
    # Mutillidae, WebGoat, crAPI, Juice Shop: answer maps not built yet.
    return 'UNLABELED', None, target + '-map-not-built', target + ':' + path, None


EVIDENCE_APPS = {'bwapp', 'mutillidae', 'crapi', 'vampi', 'webgoat'}
# Alerts checked one by one on 2026-12-08 whose verdict the response alone cannot show.
# (app, URL substring, parameter) -> (label, rule). Parameter None matches any.
MANUAL = [
    ('crapi', '/workshop/api/shop/apply_coupon', 'coupon_code', 'TP', 'manual-crapi-coupon-sqli'),  # crAPI's planted SQLi
    ('crapi', '', 'host', 'FP', 'manual-host-header-not-in-query'),
    ('crapi', '', None, 'FP', 'manual-crapi-validation-difference'),  # '%' vs junk only trips input validation
    ('bwapp', '', 'host', 'FP', 'manual-host-header-not-in-query'),
    ('bwapp', '/sqli_7.php', 'content-type', 'FP', 'manual-header-not-in-query'),
    ('bwapp', '/sqli_7.php', 'referer', 'FP', 'manual-header-not-in-query'),
    ('bwapp', '/sqli_7.php', 'user-agent', 'FP', 'manual-header-not-in-query'),  # the User-Agent bug is sqli_17
    ('mutillidae', '/index.php/%25', '', 'FP', 'manual-path-wildcard'),
    ('mutillidae', '/hints-page-wrapper.php', 'level1HintIncludeFile', 'TP', 'manual-mutillidae-hint-sqli'),  # same param errors on a quote
    ('webgoat', '/start.mvc', 'lang', 'FP', 'manual-locale-parse-error'),
]


def _content_type(row):
    m = re.search(r'(?im)^content-type:\s*([^\r\n;]+)', row.get('response_header', ''))
    return m.group(1).strip().lower() if m else ''


def evidence_label(row):
    """Label a modeled-class alert from what its own request and response show. Returns (label, rule) or None."""
    cls, alert, attack = row['cwe_class'], row['alert'], row.get('attack', '')
    body, ctype, app, url, param = row.get('response_body', ''), _content_type(row), row['app'], row['url'], row['param']
    if cls == 'xss':
        reflected = attack and attack in body and (any(ch in attack for ch in '<"\'') or 'javascript:' in attack.lower() or 'alert(' in attack)
        if 'html' in ctype:
            if reflected:
                return 'TP', 'xss-reflected-unescaped-html'
            return None
        # Not an HTML content type (JSON, XML, plain). XSS can still fire here through content sniffing or an
        # unsafe client, so this is not FP by default (John, 2026-12-08). Judged per case:
        nosniff = 'nosniff' in row.get('response_header', '').lower()
        if nosniff:
            # The server forbids content sniffing, so no browser renders this body as HTML on navigation. FP.
            return 'FP', 'xss-non-html-nosniff'
        # No nosniff: a crafted payload or an unsafe client could execute it (e.g. XML rendered with an
        # XHTML-namespaced script, or a SPA that sinks the field). Not decidable from the scan, so UNLABELED.
        return None
    if cls == 'cookie':
        cookies = [c for c in re.findall(r'(?im)^set-cookie:(.*)$', row.get('response_header', '')) if c.strip().startswith(param + '=')]
        if cookies and 'HttpOnly' in alert and all('httponly' not in c.lower() for c in cookies):
            return 'TP', 'cookie-flag-verified'
        return None
    for m_app, frag, m_param, lab, rule in MANUAL:
        if app == m_app and frag in url and (m_param is None or m_param == param):
            return lab, rule
    if cls == 'sqli':
        if re.search(r'error in your SQL syntax', body, re.I) and "'" in attack:
            return 'TP', 'sqli-db-error'
        return None
    if cls == 'path':
        if 'root:x:0:0' in body or (row.get('evidence') == 'etc' and attack == '/'):
            return 'TP', 'path-file-contents'
        if str(row.get('confidence')) == '1' and attack and attack == url.split('?')[0].rsplit('/', 1)[-1]:
            return 'FP', 'path-own-filename'
        if str(row.get('confidence')) == '1' and not row.get('evidence'):
            return 'FP', 'path-no-evidence'
        return None
    if cls == 'redirect':
        loc = re.search(r'(?im)^location:\s*(\S+)', row.get('response_header', ''))
        if param.lower() == 'host':
            # A Host-header redirect can be a real open redirect (cache poisoning, proxies that forward it), so it
            # is not FP by default (John, 2026-12-08). TP when the response really 3xx-redirects to the attacker's
            # host; otherwise there is no redirect to judge, so UNLABELED.
            marker = row.get('evidence', '') or attack
            if loc and marker and marker in loc.group(1):
                return 'TP', 'redirect-host-reflected-in-location'
            return None
        if 'Off-site' in alert:
            return ('FP', 'redirect-allowlisted-default') if row['app_variant'] == '2' else ('TP', 'redirect-user-controlled')
        if loc and attack and attack in loc.group(1):
            return 'TP', 'redirect-location-verified'
        return None
    return None


EVIDENCE_RULES = {'xss-reflected-unescaped-html', 'xss-non-html-nosniff', 'cookie-flag-verified', 'sqli-db-error',
                  'redirect-host-reflected-in-location',
                  'path-file-contents', 'path-own-filename', 'path-no-evidence', 'redirect-location-verified',
                  'redirect-user-controlled', 'redirect-allowlisted-default',
                  'wavsep-reflected-xss-off-folder'}  # hand-checked by John, but decided by echo in HTML
ANSWER_KEY_RULES = {'benchmark-expected-results', 'wavsep-false-positive-folder', 'wavsep-detection-folder', 'dvwa-level-low',
                    'dvwa-level-medium', 'dvwa-level-impossible', 'vampi-vulnerable-switch', 'bwapp-level-0'}
# Rules that follow from where the app plants its flaws, not from the alert's response (John's decisions, 2026-12-08).
STRUCTURE_RULES = {'benchmark-off-target', 'dvwa-impossible-off-target', 'wavsep-off-target'}


def label_source(rule, label):
    """answer_key | structure | evidence (derived from features a model also sees) | manual | none."""
    if label == 'UNLABELED':
        return 'none'
    if rule in ANSWER_KEY_RULES:
        return 'answer_key'
    if rule in STRUCTURE_RULES:
        return 'structure'
    if rule in EVIDENCE_RULES:
        return 'evidence'
    if rule.startswith('manual-'):
        return 'manual'
    raise ValueError('no label_source for rule ' + rule)


def apply_evidence(row):
    """Second pass: fill in UNLABELED alerts of the five added apps, and real XSS among DVWA impossible-level FPs."""
    if row['app'] in EVIDENCE_APPS and row['label'] == 'UNLABELED' and row['cwe_class'] != 'none':
        got = evidence_label(row)
        if got:
            row['label'], row['label_rule'], row['label_tier'] = got[0], got[1], 'B'
    elif row['label_rule'] == 'dvwa-impossible-off-target' and row['cwe_class'] == 'xss':
        got = evidence_label(row)
        if got and got[0] == 'TP':
            row['label'], row['label_rule'] = 'TP', got[1]
    row['label_source'] = label_source(row['label_rule'], row['label'])
    return row


def rows_for_scan(scan_dir, context):
    report = json.loads((scan_dir / 'alerts.json').read_text(encoding='utf-8'))
    scan = scan_dir.name
    target, _, variant = scan.partition('-')
    for site in report.get('site', []):
        for alert in site.get('alerts', []):
            try:
                cwe = int(alert.get('cweid') or -1)
            except ValueError:
                cwe = -1
            cls = CWE_CLASS.get(cwe)
            for inst in alert.get('instances', []):
                url, method = inst.get('uri', ''), inst.get('method', '')
                lab, tier, rule, group, ref = label(scan, url, method, cls, context, inst.get('attack', ''),
                                                   inst.get('response-body', ''), inst.get('response-header', ''))
                key = '|'.join([scan, str(alert.get('pluginid')), url, method, inst.get('param', ''), inst.get('attack', ''), inst.get('id', '')])
                yield apply_evidence({
                    'schema': 'calm-label/1', 'record_id': hashlib.sha256(key.encode('utf-8')).hexdigest(),
                    'run_id': scan, 'zap_version': report.get('@version'), 'app': target, 'app_variant': variant or None,
                    'group_id': group, 'rule_id': str(alert.get('pluginid')), 'alert': alert.get('name', alert.get('alert', '')),
                    'cwe': cwe, 'cwe_class': cls or 'none', 'wasc': alert.get('wascid'), 'risk': alert.get('riskcode'),
                    'confidence': alert.get('confidence'), 'method': method, 'url': url, 'param': inst.get('param', ''),
                    'attack': inst.get('attack', ''), 'evidence': inst.get('evidence', ''), 'other_info': inst.get('otherinfo', ''),
                    'request_header': inst.get('request-header', ''), 'request_body': inst.get('request-body', ''),
                    'response_header': inst.get('response-header', ''), 'response_body': inst.get('response-body', ''),
                    'label': lab, 'label_tier': tier, 'label_rule': rule, 'label_ref': ref,
                    # case_id: the finest independent unit within an app (a Benchmark test number, a WAVSEP case
                    # folder, a page). Safe to bootstrap over; train/test separation is done by app, not this field.
                    'case_id': (target + ':' + ref) if ref else group,
                    'quality': 'reference_consistent' if inst.get('request-header') else 'insufficient', 'issues': [], 'llm': None,
                })


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--scans', required=True)
    parser.add_argument('--benchmark-csv', required=True)
    parser.add_argument('--bwapp-bugs', help='bugs.txt from the bWAPP image')
    parser.add_argument('--out', required=True)
    args = parser.parse_args(argv)
    context = {'benchmark': load_benchmark(args.benchmark_csv),
               'bwapp': bwapp_pages(Path(args.bwapp_bugs).read_text(encoding='utf-8', errors='replace')) if args.bwapp_bugs else {}}
    summary = {}
    with open(args.out, 'w', encoding='utf-8') as out:
        for scan_dir in sorted(p for p in Path(args.scans).iterdir() if (p / 'alerts.json').exists()):
            for row in rows_for_scan(scan_dir, context):
                out.write(json.dumps(row, ensure_ascii=False) + '\n')
                s = summary.setdefault(scan_dir.name, {})
                s[row['label']] = s.get(row['label'], 0) + 1
    print(json.dumps(summary, indent=1, sort_keys=True))


if __name__ == '__main__':
    main()
