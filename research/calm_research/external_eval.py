"""Score an app the models never trained on (Juice Shop) with models trained on every other labeled app.

  python3 -I external_eval.py --rows scans/2026-12-08/labeled.jsonl --test scans/juiceshop-rescan/labeled-juiceshop.jsonl \
      --llm-dir pipeline/out/llm --research /mnt/project-files/CALM/research --out research/out/juiceshop-eval

Models, all fitted on --rows only (tier A and B rows; the test app is never in them):
  raw_llm       (1 + signed confidence) / 2, no training
  llm_platt     raw LLM score with a Platt calibrator fitted on the training apps
  constrained   constrained.py's monotone shallow tree, no bug-class features, calibrated on held-out training groups
  tree_current  pipeline/train_per_llm.py's per-LLM tree
  zap_baseline  pipeline's no-LLM tree
Reported on the test rows: AUROC with a 95% bootstrap interval over case_id, FPs removed at 95% of TPs kept,
ECE (10 bins) and Brier before and after per-app recalibration (recalibrate.py's prior-centred logistic, fitted on
about --recal-n alerts drawn as whole cases, measured on the rest, 300 draws), and how the low/medium/high bands hold.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--test', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--test-llm-dir', help='folder with the test rows\' predictions, if kept apart from --llm-dir')
    ap.add_argument('--research', required=True, help="folder holding calm_research/ (constrained.py, recalibrate.py)")
    ap.add_argument('--out', required=True)
    ap.add_argument('--recal-n', type=int, default=50)
    ap.add_argument('--min-test', type=int, default=20)
    ap.add_argument('--bands', default='0.3,0.7', help='P(TP) cut points: below first = low, above second = high')
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path(a.research) / 'calm_research'))
    import constrained as C
    import recalibrate as R
    import gbdt
    import train_per_llm as T
    C.CURATED[:] = [c for c in C.CURATED if not c.startswith('class_')]

    train = [r for r in C.load_jsonl(a.rows) if r.get('label') in ('TP', 'FP') and r.get('label_tier') in ('A', 'B')]
    test = [r for r in C.load_jsonl(a.test) if r.get('label') in ('TP', 'FP')]
    test_apps = {r['app'] for r in test}
    assert not test_apps & {r['app'] for r in train}, 'test app is in the training rows'
    ytr = np.array([int(r['label'] == 'TP') for r in train])
    y = np.array([int(r['label'] == 'TP') for r in test])
    units = np.array([str(r.get('case_id') or r['group_id']) for r in test])
    scores = {}
    base_tr = [T.base_features(T.as_finding(r)) for r in train]
    base_te = [T.base_features(T.as_finding(r)) for r in test]
    m = T.train_calibrated(train, base_tr)
    scores['zap_baseline'] = np.array([gbdt.calibrated(m, x) for x in base_te])
    coverage = {}
    for llm in C.LLMS:
        preds = {p['record_id']: p for p in C.load_jsonl(Path(a.llm_dir) / llm / 'predictions.jsonl')}
        if a.test_llm_dir:
            preds.update({p['record_id']: p for p in C.load_jsonl(Path(a.test_llm_dir) / llm / 'predictions.jsonl')})
        coverage[llm] = {'answered': int(sum(C.signed(preds.get(r['record_id']))[2] == 0 for r in test)), 'rows': len(test)}
        Xtr, Xte = C.curated_matrix(train, preds), C.curated_matrix(test, preds)
        i = C.CURATED.index('llm_signed')
        raw_tr, raw_te = (1 + Xtr[:, i]) / 2, (1 + Xte[:, i]) / 2
        scores[llm + ':raw_llm'] = raw_te
        scores[llm + ':llm_platt'] = C.fit_llm_platt(raw_tr, ytr)(raw_te)
        f, _ = C.fit_constrained(train, Xtr, ytr)
        scores[llm + ':constrained'] = f(Xte)
        mt = T.train_calibrated(train, [b + T.llm_vector(preds.get(r['record_id'])) for b, r in zip(base_tr, train)])
        scores[llm + ':tree_current'] = np.array([gbdt.calibrated(mt, b + T.llm_vector(preds.get(r['record_id'])))
                                                  for b, r in zip(base_te, test)])
        print('  %s done' % llm, flush=True)

    from sklearn.metrics import roc_auc_score
    rules = np.array([r.get('label_rule') or '' for r in test])
    pw = np.array([1.0 / (rules == k).sum() for k in rules])
    lo, hi = [float(x) for x in a.bands.split(',')]
    rng = np.random.default_rng(20261209)
    two = len(set(y.tolist())) == 2
    report = {'train_rows': len(train), 'test_rows': len(test), 'test_tp': int(y.sum()), 'test_fp': int((1 - y).sum()),
              'test_cases': int(len(set(units.tolist()))), 'llm_coverage': coverage, 'bands': [lo, hi],
              'recal_n': a.recal_n, 'models': {}}

    def band_table(p, yy):
        out = {}
        for name, sel in (('low', p < lo), ('medium', (p >= lo) & (p <= hi)), ('high', p > hi)):
            out[name] = {'n': int(sel.sum()), 'tp_share': None if not sel.any() else round(float(yy[sel].mean()), 3)}
        return out

    for name, p in scores.items():
        p = np.asarray(p, dtype=float)
        e = {'ece': round(R.ece(p, y), 3), 'brier': round(float(np.mean((p - y) ** 2)), 3), 'bands': band_table(p, y)}
        if two:
            e.update(C.metrics(p, y, units))
            # Each labeling pattern counted once: rows weighted 1 / (rows sharing the label_rule).
            e['auroc_pattern_weighted'] = round(float(roc_auc_score(y, p, sample_weight=pw)), 3)
        e['by_pattern'] = {k: {'n': int((rules == k).sum()), 'label': test[int(np.where(rules == k)[0][0])]['label'],
                               'mean_p_tp': round(float(p[rules == k].mean()), 3), 'min': round(float(p[rules == k].min()), 3),
                               'max': round(float(p[rules == k].max()), 3)} for k in sorted(set(rules.tolist()))}
        if len(y) - a.recal_n >= a.min_test:
            eces, briers, pooled_p, pooled_y = [], [], [], []
            for _ in range(R.REPS):
                cal = R.draw_cases(units, a.recal_n, rng)
                if (~cal).sum() < a.min_test:
                    continue
                w = R.fit_recal(R.logit(p[cal]), y[cal])
                q = 1 / (1 + np.exp(-(w[0] * R.logit(p[~cal]) + w[1])))
                eces.append(R.ece(q, y[~cal])); briers.append(float(np.mean((q - y[~cal]) ** 2)))
                pooled_p.append(q); pooled_y.append(y[~cal])
            if eces:
                e['recal'] = {'ece': R.summary(eces), 'brier': R.summary(briers), 'draws': len(eces),
                              'bands_pooled': band_table(np.concatenate(pooled_p), np.concatenate(pooled_y))}
        report['models'][name] = e
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    with open(out / 'scores.jsonl', 'w', encoding='utf-8') as h:
        for i, r in enumerate(test):
            h.write(json.dumps({'record_id': r['record_id'], 'app': r['app'], 'label': r['label'], 'unit': units[i],
                                'label_rule': r.get('label_rule'), 'cwe_class': r.get('cwe_class'),
                                **{k: round(float(v[i]), 6) for k, v in scores.items()}}) + '\n')
    (out / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('train_rows', 'test_rows', 'test_tp', 'test_fp', 'test_cases', 'llm_coverage')}))
    for name, e in report['models'].items():
        print('%-20s AUROC %s %s w=%s | FP removed@95 %s | ECE %.2f -> %s | bands %s' % (
            name, e.get('auroc') and round(e['auroc'], 3), e.get('auroc_ci95'), e.get('auroc_pattern_weighted'), e.get('fp_removed_95'), e['ece'],
            e.get('recal', {}).get('ece', {}).get('median'), {k: (v['n'], v['tp_share']) for k, v in e['bands'].items()}))


if __name__ == '__main__':
    main()
