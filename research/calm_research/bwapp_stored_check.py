"""Lists the bWAPP reflected-XSS rows labeled TP on pages that show stored entries, for a hand check.

  python3 -I research/calm_research/bwapp_stored_check.py --rows scans/2026-12-08/labeled.jsonl \
      --llm-dir pipeline/out/llm --out research/out/final-eval/bwapp-stored-check.json

The worry (final evaluation, 2026-12-11): on sqli_7.php, xss_stored_1.php and htmli_stored.php the page lists every
blog entry stored so far, unescaped. ZAP's reflected-XSS rule tests one input at a time (a header, a cookie, a form
field) and then finds its payload in the response. For most inputs the payload it finds was stored by an earlier
request to the `entry` field, not sent back from the input under test. Per row this script records where the payload
appears: inside the stored-entries table (after a timestamp cell) or anywhere else on the page, and whether the
request itself put the payload in `entry`. Rows are grouped by page, tested input, security level and ZAP rule.
Pattern A: the tested input is `entry` itself. B: the persistent-XSS rule (40014) on another input. C: the reflected
rule (40012) on an input the page does not show.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, unquote_plus

PAGES = ('sqli_7.php', 'xss_stored_1.php', 'htmli_stored.php')
STAMP = re.compile(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d</td>\s*<td>[^\n]*$')


def facts(r):
    body, ev = r['response_body'], r['evidence'] or r['attack']
    in_table = elsewhere = 0
    for m in re.finditer(re.escape(ev), body):
        if STAMP.search(body[max(0, m.start() - 400):m.start()]):
            in_table += 1
        else:
            elsewhere += 1
    form = dict(p.split('=', 1) for p in (r.get('request_body') or '').split('&') if '=' in p)
    entry = unquote_plus(form.get('entry', ''))
    return {'in_table': in_table, 'elsewhere': elsewhere, 'entry_sent': entry, 'entry_has_payload': bool(ev) and ev in entry}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    preds = {l: {p['record_id']: p for p in map(json.loads, open(Path(a.llm_dir) / l / 'predictions.jsonl', encoding='utf-8'))}
             for l in ('opus', 'gpt', 'gemini')}
    groups = {}
    for line in open(a.rows, encoding='utf-8'):
        r = json.loads(line)
        page = urlsplit(r['url']).path.split('/')[1] if '/' in urlsplit(r['url']).path else ''
        if not (r['app'] == 'bwapp' and r.get('cwe_class') == 'xss' and r['label'] == 'TP' and page in PAGES):
            continue
        f = facts(r)
        where = 'own entry' if f['entry_has_payload'] else 'elsewhere on page' if f['elsewhere'] else 'stored table only'
        key = (page, r['param'] or '(URL path)', str(r.get('app_variant')), where, r['rule_id'])
        g = groups.setdefault(key, {'page': page, 'input': r['param'] or '(URL path)', 'level': str(r.get('app_variant')), 'where': where, 'rule': r['rule_id'],
                                    'rows': 0, 'record_ids': [], 'label_rules': set(), 'verdicts': {l: {} for l in preds}, 'example': None})
        g['rows'] += 1
        g['record_ids'].append(r['record_id'])
        g['label_rules'].add(r.get('label_rule'))
        for l in preds:
            v = (preds[l].get(r['record_id']) or {}).get('verdict') or 'NO_ANSWER'
            g['verdicts'][l][v] = g['verdicts'][l].get(v, 0) + 1
        if g['example'] is None:
            body, ev = r['response_body'], r['evidence'] or r['attack']
            i = body.find(ev)
            head = r['request_header'].split('\r\n')
            tested = next((h for h in head if h.lower().startswith(r['param'].lower() + ':')), '') if r['param'] else ''
            cookie = next((h for h in head if h.lower().startswith('cookie:')), '')
            g['example'] = {'request_line': head[0], 'tested_header': tested, 'cookie': cookie if r['param'] in cookie else '',
                            'request_body': r.get('request_body', ''), 'attack': r['attack'], 'evidence': ev,
                            'snippet': re.sub(r'\s+', ' ', body[max(0, i - 260):i + len(ev) + 60]), **f}
    out = sorted(groups.values(), key=lambda g: (g['page'], g['input'], g['level'], g['rule']))
    for g in out:
        g['label_rules'] = sorted(x or '' for x in g['label_rules'])
        g['pattern'] = ('A' if g['input'] == 'entry' else 'B' if g['rule'] == '40014' else 'C')
    Path(a.out).write_text(json.dumps(out, indent=1), encoding='utf-8')
    tot = {}
    for g in out:
        tot[g['where']] = tot.get(g['where'], 0) + g['rows']
    print(len(out), 'groups', sum(g['rows'] for g in out), 'rows', tot)
    for g in out:
        print(g['pattern'], g['rows'], g['where'], '|', g['rule'], g['page'], g['input'], 'L' + g['level'], '| opus', g['verdicts']['opus'])


if __name__ == '__main__':
    main()
