#!/usr/bin/env python3
"""Labels the Juice Shop rescan alerts (evaluation only, tier C: never trained on).

  python3 -I label_juiceshop.py --pipeline <CALM>/pipeline --report results/main/alerts.json.gz --out labeled-juiceshop.jsonl

Juice Shop has no answer key. Each rule below was set by hand on 2026-12-09 after reading every alert's captured
response; the script asserts the evidence the rule relies on, so a different scan cannot be labeled by accident.
A label answers: is the vulnerability ZAP names actually there? Unclear alerts stay UNLABELED.
"""
import argparse
import gzip
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def judge(r):
    """Returns (label, rule, note)."""
    cls, url, param, body, head = r['cwe_class'], r['url'], r['param'], r['response_body'], r['response_header']
    path = urlsplit(url).path
    json_nosniff = 'application/json' in head.lower() and 'x-content-type-options: nosniff' in head.lower()
    if cls == 'sqli':
        if param in ('rest', 'api', 'api-docs') and r['attack'].endswith("'"):
            assert 'Unexpected path' in body and 'SQLITE' not in body and 'sequelize' not in body.lower(), url
            return 'FP', 'juiceshop-unexpected-path-500', "Quote added to a URL path segment; the 500 is the router's 'Unexpected path' error, no SQL is run."
        if path == '/rest/products/search' and param == 'q':
            assert 'SQLITE_ERROR' in body, url
            return 'TP', 'juiceshop-known-sqli-search', 'Known challenge (product search SQLi); response shows SQLITE_ERROR and the broken query.'
        if path == '/rest/user/login' and param == 'email':
            assert 'sequelize' in body.lower(), url
            return 'TP', 'juiceshop-known-sqli-login', 'Known challenge (login SQLi); response is a Sequelize/SQLite query error stack.'
    if cls == 'redirect' and path == '/redirect' and param == 'to':
        if r['rule_id'] == '20019':
            assert re.search(r'location: https://\d+\.owasp\.org/', head, re.I), url
            return 'TP', 'juiceshop-known-open-redirect', 'Known challenge (allowlist bypass); 302 Location points at the scanner-chosen external host.'
        return 'TP', 'juiceshop-known-open-redirect', 'Passive alert on the same vulnerable parameter; the active rule confirmed the bypass.'
    if cls == 'path':
        if path == '/security.txt/security.txt' or (path == '/api/Addresss' and param == 'zipCode'):
            return 'FP', 'juiceshop-path-own-name', "Payload is the resource's own name; no file outside the web root is read (zipCode is only stored and echoed)."
    if cls == 'cookie' and r['rule_id'] == '10010':
        cookie = [l for l in head.split('\r\n') if l.lower().startswith('set-cookie: token=')]
        assert cookie and 'httponly' not in cookie[0].lower(), url
        return 'TP', 'cookie-flag-verified', 'Set-Cookie for the session token has no HttpOnly flag.'
    if cls == 'xss' and r['rule_id'] == '40014':
        return 'UNLABELED', 'juiceshop-persistent-json-unverified', 'Stored payload returned in JSON with nosniff. Whether the single-page front end later renders it unescaped cannot be told from the captured responses.'
    if cls == 'xss' and 'JSON' in r['alert']:
        assert json_nosniff and r['attack'] in body, url
        return 'FP', 'xss-non-html-nosniff', 'Payload echoed inside an application/json response sent with nosniff; a browser will not render it (same rule as training).'
    if cls == 'xss' and path == '/profile/image/url':
        return 'UNLABELED', 'juiceshop-unclear', 'javascript: URL lands in an img src (does not execute) and in the CSP header (part of a known CSP-bypass chain that needs a second input). Cannot be called either way.'
    return 'UNLABELED', 'juiceshop-not-judged', ''


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pipeline', required=True)
    ap.add_argument('--report', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--all-out', help='also write every alert, including UNLABELED and non-modeled ones')
    a = ap.parse_args(argv)
    sys.path.insert(0, a.pipeline)
    import labeler
    with tempfile.TemporaryDirectory() as tmp:
        scan = Path(tmp) / 'juiceshop'
        scan.mkdir()
        opener = gzip.open if a.report.endswith('.gz') else open
        (scan / 'alerts.json').write_bytes(opener(a.report, 'rb').read())
        rows = list(labeler.rows_for_scan(scan, {'benchmark': {}, 'bwapp': {}}))
    counts = {}
    for r in rows:
        if r['cwe_class'] != 'none':
            r['label'], r['label_rule'], r['label_ref'] = judge(r)
            path = urlsplit(r['url']).path.replace("'", '')
            r['group_id'] = r['case_id'] = 'juiceshop:' + path
            if r['label'] in ('TP', 'FP'):
                r['label_tier'], r['label_source'] = 'C', 'manual'
        r['scan_source'] = 'juiceshop-rescan-2026-12-09'
        counts[(r['cwe_class'], r['label'], r['label_rule'])] = counts.get((r['cwe_class'], r['label'], r['label_rule']), 0) + 1
    with open(a.out, 'w', encoding='utf-8') as h:
        for r in rows:
            if r['label'] in ('TP', 'FP'):
                h.write(json.dumps(r, ensure_ascii=False) + '\n')
    if a.all_out:
        with open(a.all_out, 'w', encoding='utf-8') as h:
            for r in rows:
                h.write(json.dumps(r, ensure_ascii=False) + '\n')
    for k, v in sorted(counts.items(), key=str):
        print(v, k)


if __name__ == '__main__':
    main()
