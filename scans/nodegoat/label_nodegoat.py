#!/usr/bin/env python3
"""Labels the NodeGoat scan alerts (evaluation only, tier C: never trained on).

  python3 -I label_nodegoat.py --pipeline <CALM>/pipeline --report results/alerts.json --out labeled-nodegoat.jsonl

NodeGoat has no answer key, but its source is open. Each rule below was set by hand on 2026-12-11 from the alert's
captured response and the handler's source (OWASP/NodeGoat, commit in results/nodegoat-commit.txt), before any LLM
answer existed. The script asserts the evidence each rule relies on, so another scan cannot be labeled by accident.
A label answers: is the vulnerability ZAP names actually there? An alert that names the wrong flaw on an input that
has a different real one is FP (John, 2026-12-12). Alerts that cannot be called stay UNLABELED.
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

PROFILE_ATTR = {'ssn', 'dob', 'bankAcc', 'bankRouting', 'address'}
HEADERS = {'content-type', 'host', 'referer', 'user-agent'}


def judge(r):
    """Returns (label, rule, note)."""
    cls, rule, param, body, head = r['cwe_class'], r['rule_id'], r['param'], r['response_body'], r['response_header']
    path = urlsplit(r['url']).path
    if cls == 'xss' and rule == '40012':
        ev = r['evidence']
        if path == '/profile' and param in ('firstName', 'lastName'):
            assert '</i> ' in body and ev in body and '<scrIpt>alert(1);</scRipt>' in ev, r['url']
            return 'TP', 'nodegoat-xss-script-in-html', 'Script tag echoed unescaped into the page body (templates run with autoescape off).'
        if (path == '/profile' and param in PROFILE_ATTR) or (path == '/benefits' and param == 'benefitStartDate'):
            assert ('value="%s"' % ev) in body and ev.startswith('"'), r['url']
            return 'TP', 'nodegoat-xss-attribute-breakout', 'Double quote echoed unescaped inside value="...": the input closes the attribute, so an event handler can be injected.'
        if path == '/login' and param == 'userName':
            assert 'value=""><scrIpt>alert(1);</scRipt>"' in body, r['url']
            return 'TP', 'nodegoat-xss-script-in-html', 'Login error page echoes userName unescaped; the script tag lands outside the attribute.'
        if path == '/memos' and param in HEADERS:
            assert '<p>;alert(1);</p>' in body and ('memo=' in r['request_body'] and ';alert' not in r['request_body']), r['url']
            return 'FP', 'nodegoat-xss-header-not-reflected', 'The request header is not echoed anywhere. The matched text is a memo stored by an earlier request, shown as plain text in a paragraph.'
        if path == '/memos' and param == 'memo':
            return 'UNLABELED', 'nodegoat-memo-marked-unverified', 'The payload shown is harmless text in a paragraph and script tags are escaped, but memos go through marked 0.3.5, which has known sanitizer bypasses (the app\'s insecure-components lesson). Real flaw, not shown by this evidence.'
    if cls == 'xss' and rule == '40026':
        return 'FP', 'nodegoat-dom-xss-is-form-xss', 'ZAP reports DOM XSS through the URL fragment. No script on the page reads the fragment; the alert box fired because the rule also typed the payload into the form fields, which are reflected or stored unescaped. XSS is on the page, but not the kind or input ZAP names. FP by John\'s rule of 2026-12-12: the label judges what ZAP reports.'
    if cls == 'xss' and rule == '40014' and path == '/memos' and param == 'memo':
        return 'UNLABELED', 'nodegoat-memo-marked-unverified', 'Stored copy of the same harmless memo text; see the reflected memo alert.'
    if cls == 'redirect' and path == '/learn' and param == 'url':
        loc = re.search(r'^location: (\S+)', head, re.I | re.M)
        assert loc and not loc.group(1).startswith('http://nodegoat'), r['url']
        if rule == '20019':
            assert re.match(r'https://\d+\.owasp\.org', loc.group(1)), r['url']
            return 'TP', 'nodegoat-known-open-redirect', 'Known flaw (res.redirect(req.query.url)); 302 Location is the scanner-chosen external host.'
        return 'TP', 'nodegoat-known-open-redirect', 'Passive alert on the same vulnerable parameter; the active rule confirmed it.'
    if cls == 'path' and path.startswith('/allocations/') and param == 'threshold':
        return 'FP', 'nodegoat-path-no-file-access', 'threshold only goes into a MongoDB $where string; the handler reads no file. (The parameter has a NoSQL injection, which is not what this alert names.)'
    if cls == 'sqli' and path == '/contributions' and param in ('preTax', 'afterTax', 'roth'):
        assert r['attack'] == '2-2', r['url']
        return 'FP', 'nodegoat-sqli-is-ssjs-eval', 'There is no SQL: the app uses MongoDB and "2-2" is evaluated by eval() in the handler. The SQL injection ZAP names is absent, though the same parameter has a worse flaw (server-side JavaScript injection). FP by John\'s rule of 2026-12-12: the label judges what ZAP reports.'
    return 'UNLABELED', 'nodegoat-not-judged', ''


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pipeline', required=True)
    ap.add_argument('--report', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--modeled-out', help='also write every alert in a modeled class, UNLABELED ones included (for the LLM run)')
    a = ap.parse_args(argv)
    sys.path.insert(0, a.pipeline)
    import labeler
    with tempfile.TemporaryDirectory() as tmp:
        scan = Path(tmp) / 'nodegoat'
        scan.mkdir()
        (scan / 'alerts.json').write_bytes(Path(a.report).read_bytes())
        rows = list(labeler.rows_for_scan(scan, {'benchmark': {}, 'bwapp': {}}))
    counts = {}
    for r in rows:
        if r['cwe_class'] != 'none':
            r['label'], r['label_rule'], r['label_ref'] = judge(r)
            r['group_id'] = r['case_id'] = 'nodegoat:' + re.sub(r'/\d+$', '/N', urlsplit(r['url']).path)
            r['label_tier'], r['label_source'] = 'C', 'manual'
        r['scan_source'] = 'nodegoat-2026-12-11'
        k = (r['cwe_class'], r['rule_id'], r['label'], r.get('label_rule'))
        counts[k] = counts.get(k, 0) + 1
    with open(a.out, 'w', encoding='utf-8') as h:
        for r in rows:
            if r['label'] in ('TP', 'FP'):
                h.write(json.dumps(r, ensure_ascii=False) + '\n')
    if a.modeled_out:
        with open(a.modeled_out, 'w', encoding='utf-8') as h:
            for r in rows:
                if r['cwe_class'] != 'none':
                    h.write(json.dumps(r, ensure_ascii=False) + '\n')
    for k, v in sorted(counts.items(), key=str):
        print(v, k)


if __name__ == '__main__':
    main()
