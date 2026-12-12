"""Markdown tables from final_eval.py's report.json.

  python3 -I research/calm_research/final_tables.py research/out/final-eval/report.json > research/out/final-eval/tables.md
"""
import json
import sys

r = json.load(open(sys.argv[1], encoding='utf-8'))
N = {'opus': 'Claude Opus 5.5', 'gpt': 'GPT-6.2 Astra', 'gemini': 'Gemini 3.8 Flash'}
APP = {'benchmark': 'Benchmark', 'bwapp': 'bWAPP', 'dvwa': 'DVWA', 'mutillidae': 'Mutillidae', 'wavsep': 'WAVSEP',
       'pooled': 'All five pooled', 'juiceshop': 'Juice Shop', 'nodegoat': 'NodeGoat'}
TS = [0.1, 0.2, 0.3, 0.5, 0.7]
HEAD = ['| %s | Real / false | LLM | AUROC [95%%] | Brier | Brier skill | ECE | Real alerts in low band | False alerts in low band |',
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']


def pct(x):
    return '-' if x is None else '%.0f%%' % (100 * x)


def sw(e, t):
    return next(x for x in e['sweep'] if x['t'] == t)


def rows(name, get):
    for i, l in enumerate(N):
        e = get(l)
        s = sw(e, 0.3)
        yield '| %s | %s | %s | %.2f [%.2f–%.2f] | %.3f | %+.2f | %.2f | %d of %d (%s) | %d of %d (%s) |' % (
            name if i == 0 else '', '%d / %d' % (e['n_tp'], e['n_fp']) if i == 0 else '', N[l], e['auroc'], e['auroc_ci95'][0],
            e['auroc_ci95'][1], e['brier'], e['brier_skill'], e['ece'], s['tp_missed_n'], e['n_tp'], pct(s['tp_missed']),
            s['fp_removed_n'], e['n_fp'], pct(s['fp_removed']))


L = ['### Leave-one-app-out, per fold (CALM tree)\n', HEAD[0] % 'Held-out app', HEAD[1]]
for app in r['loao_folds'] + ['pooled']:
    L += rows(APP[app], lambda l, app=app: r['loao'][l + ':tree'][app])
L += ['\n### Held-out apps, shipped tree files\n', HEAD[0] % 'App', HEAD[1]]
for app in r['external']:
    L += rows(APP.get(app, app), lambda l, app=app: r['external'][app]['models'][l + ':tree'])
L += ['\n### Real alerts missed, false alerts removed, if everything scoring below t is dismissed\n',
      '| Test set | LLM | ' + ' | '.join('t = %.1f' % t for t in TS) + ' |', '| --- | --- | ' + ' | '.join('---' for _ in TS) + ' |']
sets = [('Leave-one-app-out pooled', lambda l: r['loao'][l + ':tree']['pooled'])]
sets += [(APP.get(a, a), lambda l, a=a: r['external'][a]['models'][l + ':tree']) for a in r['external']]
for name, get in sets:
    for i, l in enumerate(N):
        e = get(l)
        L.append('| %s | %s | ' % ('%s (%d real, %d false)' % (name, e['n_tp'], e['n_fp']) if i == 0 else '', N[l])
                 + ' | '.join('%s missed, %s removed' % (pct(sw(e, t)['tp_missed']), pct(sw(e, t)['fp_removed'])) for t in TS) + ' |')
cols = r['loao_folds'] + ['pooled']
L += ['\n### Against baselines (AUROC / false positives removed with 95% of real alerts kept / ECE)\n',
      '| Model | ' + ' | '.join(APP[c] for c in cols + list(r['external'])) + ' |', '| --- | ' + ' | '.join('---' for _ in cols + list(r['external'])) + ' |']
models = [('ZAP alone (no-LLM tree)', 'zap_only'), ("Teammate's 528-row fallback", 'fallback_528')]
for l in N:
    models += [(N[l] + ', raw verdict', l + ':raw_llm'), (N[l] + ', CALM tree', l + ':tree')]
for name, k in models:
    cells = [r['loao'][k][c] for c in cols] + [r['external'][a]['models'][k] for a in r['external']]
    L.append('| %s | ' % name + ' | '.join('%.2f / %s / %.2f' % (e['auroc'], pct(e.get('fp_removed_95')), e['ece']) for e in cells) + ' |')
print('\n'.join(L))
