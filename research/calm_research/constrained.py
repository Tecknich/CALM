"""Constrained GBDT on top of an LLM verdict, compared leave-one-app-out with the raw LLM, the per-LLM trees and the ZAP baseline.

  python3 -I constrained.py --rows scans/2026-12-08/labeled.jsonl --llm-dir pipeline/out/llm \
      --heldout pipeline/out/checkpoint-v5/heldout.jsonl --out research/out/constrained-v5

Design (John approved trying this on 2026-12-09):
  * main input: the LLM's signed confidence (+conf for TRUE_POSITIVE, -conf for FALSE_POSITIVE, 0 for UNCERTAIN),
    under a monotone +1 constraint, so a more confident FALSE_POSITIVE can never raise P(TP)
  * shallow trees (depth 2, 4 leaves) and a small curated ZAP feature set; no raw HTTP sizes, status codes or bodies
  * calibration fitted last, on held-out groups of the training apps (isotonic at 500+ rows, Platt below)
Compared against, on the same held-out rows:
  raw_llm       (1 + signed confidence) / 2, no training at all
  llm_platt     raw LLM score with only a Platt calibrator fitted on the training apps
  tree_current  pipeline/train_per_llm.py's per-LLM tree (held-out scores from the checkpoint)
  zap_baseline  pipeline's no-LLM tree (same checkpoint)
Metrics per held-out app: AUROC with a 95% bootstrap interval (resampling case_id, else group_id, 1000 reps),
ECE (10 bins), Brier, FPs removed at 95% TP retention. Plus the Benchmark same-class SQLi slice
(label_source=answer_key, cwe_class=sqli). Scored twice: all labeled rows, and rows not labeled from response evidence.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import features as F  # noqa: E402  (puts pipeline/ and the prototype on sys.path)
import gbdt  # noqa: E402
from phase2 import validate_groups  # noqa: E402
from train_per_llm import weights as pipeline_weights  # noqa: E402

LLMS = ['opus', 'gpt', 'gemini']
# ZAP risk and confidence are left out: until features.code() (2026-12-09) they were read as -1 for every row, so
# the trees never used them, and putting confidence in properly made the trees lean on it as a rule-type shortcut
# (see weak_conf.py and research/out/weak-conf). Leaving them out reproduces the shipped trees exactly.
CURATED = ['llm_signed', 'llm_uncertain', 'llm_no_answer', 'evidence_in_response',
           'attack_in_response', 'attack_in_request', 'attack_is_timing', 'trigger_missing', 'quality_ok']
CURATED += ['class_' + c for c in F.CLASSES]
MONOTONE = {'llm_signed': 1}
LGB = dict(n_estimators=150, learning_rate=0.05, max_depth=2, num_leaves=4, min_child_samples=30, reg_lambda=5.0,
           subsample=0.8, subsample_freq=1, monotone_constraints_method='advanced', verbose=-1, random_state=7)
HONEST = {'answer_key', 'structure', 'manual'}


def load_jsonl(path):
    with open(path, encoding='utf-8') as h:
        return [json.loads(l) for l in h if l.strip()]


def signed(pred):
    if not pred or pred.get('outcome') != 'ok' or pred.get('verdict') not in ('TRUE_POSITIVE', 'FALSE_POSITIVE', 'UNCERTAIN'):
        return 0.0, 0, 1
    c = float(pred.get('confidence') or 0.0)
    v = pred['verdict']
    return (c if v == 'TRUE_POSITIVE' else -c if v == 'FALSE_POSITIVE' else 0.0), int(v == 'UNCERTAIN'), 0


def curated_matrix(rows, preds):
    base, names = F.build(rows, 'zapmeta')
    idx = {n: i for i, n in enumerate(names)}
    out = []
    for r, b in zip(rows, base):
        s, u, na = signed(preds.get(r['record_id']))
        v = {'llm_signed': s, 'llm_uncertain': u, 'llm_no_answer': na, 'quality_ok': int(r.get('quality') == 'reference_consistent')}
        out.append([v[n] if n in v else b[idx[n]] for n in CURATED])
    return np.array(out, dtype=float)


def calibrator(scores, y):
    if len(set(y.tolist())) < 2:
        return lambda s: s
    if len(y) >= 500:
        iso = IsotonicRegression(out_of_bounds='clip', y_min=0, y_max=1).fit(scores, y)
        return iso.predict
    z = lambda s: np.log(np.clip(s, 1e-6, 1 - 1e-6) / np.clip(1 - s, 1e-6, 1)).reshape(-1, 1)  # noqa: E731
    lr = LogisticRegression(C=1e6).fit(z(scores), y)
    return lambda s: lr.predict_proba(z(s))[:, 1]


def fit_constrained(rows, X, y, seed=7):
    import lightgbm as lgb
    groups = np.array([r['group_id'] for r in rows])
    fit_i, cal_i = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed).split(X, y, groups))
    validate_groups(groups[fit_i].tolist(), groups[cal_i].tolist())
    mono = [MONOTONE.get(n, 0) for n in CURATED]
    m = lgb.LGBMClassifier(monotone_constraints=mono, **LGB)
    m.fit(X[fit_i], y[fit_i], sample_weight=np.array(pipeline_weights([rows[i] for i in fit_i])))
    cal = calibrator(m.predict_proba(X[cal_i])[:, 1], y[cal_i])
    return lambda Z: cal(m.predict_proba(Z)[:, 1]), m


def fit_llm_platt(raw, y):
    z = np.log(np.clip(raw, 1e-6, 1 - 1e-6) / np.clip(1 - raw, 1e-6, 1)).reshape(-1, 1)
    lr = LogisticRegression(C=1e6).fit(z, y)
    return lambda s: lr.predict_proba(np.log(np.clip(s, 1e-6, 1 - 1e-6) / np.clip(1 - s, 1e-6, 1)).reshape(-1, 1))[:, 1]


def boot_auc(p, y, units, reps=1000, seed=20261208):
    if len(set(y.tolist())) < 2:
        return None
    rng = np.random.default_rng(seed)
    uniq = np.unique(units)
    by = {u: np.where(units == u)[0] for u in uniq}
    vals = []
    for _ in range(reps):
        pick = np.concatenate([by[u] for u in rng.choice(uniq, size=len(uniq), replace=True)])
        if len(set(y[pick].tolist())) == 2:
            vals.append(roc_auc_score(y[pick], p[pick]))
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]


def metrics(p, y, units):
    m = gbdt.metrics(p.tolist(), y.tolist())
    return {'n': int(len(y)), 'n_fp': int((y == 0).sum()), 'auroc': m['auroc'], 'auroc_ci95': boot_auc(p, y, units),
            'ece': m['ece_10bin'], 'brier': m['brier'], 'fp_removed_95': m['fp_removed_at_95pct_tp_retention']}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--heldout', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--no-class', action='store_true', help='drop class_* features (shortcut check)')
    ap.add_argument('--train-sources', default='', help='label_source values to train on (default all)')
    a = ap.parse_args(argv)
    if a.no_class:
        CURATED[:] = [c for c in CURATED if not c.startswith('class_')]
    rows = [r for r in load_jsonl(a.rows) if r.get('label') in ('TP', 'FP') and r.get('label_tier') in ('A', 'B')]
    y = np.array([int(r['label'] == 'TP') for r in rows])
    apps = np.array([r['app'] for r in rows])
    units = np.array([str(r.get('case_id') or r['group_id']) for r in rows])
    honest = np.array([r.get('label_source') in HONEST for r in rows])
    slice_sqli = np.array([r['app'] == 'benchmark' and r.get('label_source') == 'answer_key' and r.get('cwe_class') == 'sqli' for r in rows])
    train_ok = np.array([not a.train_sources or r.get('label_source') in set(a.train_sources.split(',')) for r in rows])
    held = {h['record_id']: h for h in load_jsonl(a.heldout)}
    eval_apps = [x for x in sorted(set(apps.tolist())) if len(set(y[apps == x].tolist())) == 2 and (y[apps == x] == 1).sum() >= 5]
    scores = {}
    zap = np.array([held.get(r['record_id'], {}).get('baseline', np.nan) for r in rows], dtype=float)
    scores['zap_baseline'] = zap
    for llm in LLMS:
        preds = {p['record_id']: p for p in load_jsonl(Path(a.llm_dir) / llm / 'predictions.jsonl')}
        X = curated_matrix(rows, preds)
        raw = (1 + X[:, CURATED.index('llm_signed')]) / 2
        scores[llm + ':raw_llm'] = raw
        scores[llm + ':tree_current'] = np.array([held.get(r['record_id'], {}).get(llm, np.nan) for r in rows], dtype=float)
        cons, platt = np.full(len(y), np.nan), np.full(len(y), np.nan)
        for app in eval_apps:
            tr = np.where((apps != app) & train_ok)[0]
            te = np.where(apps == app)[0]
            f, _ = fit_constrained([rows[i] for i in tr], X[tr], y[tr])
            cons[te] = f(X[te])
            platt[te] = fit_llm_platt(raw[tr], y[tr])(raw[te])
        scores[llm + ':constrained'] = cons
        scores[llm + ':llm_platt'] = platt
        print('  %s done' % llm, flush=True)
    report = {'rows': len(rows), 'train_sources': a.train_sources or 'all', 'curated_features': CURATED,
              'monotone': MONOTONE, 'lgb_params': LGB, 'eval_apps': eval_apps, 'results': {}}
    for scope, mask in (('all_rows', np.ones(len(y), bool)), ('no_evidence_labels', honest)):
        res = {}
        for name, p in scores.items():
            entry = {}
            for app in eval_apps:
                sel = (apps == app) & mask & ~np.isnan(p)
                if sel.sum() and len(set(y[sel].tolist())) == 2:
                    entry[app] = metrics(p[sel], y[sel], units[sel])
            sel = slice_sqli & mask & ~np.isnan(p)
            if sel.sum():
                entry['benchmark_sqli_same_class'] = metrics(p[sel], y[sel], units[sel])
            res[name] = entry
        report['results'][scope] = res
    Path(a.out).mkdir(parents=True, exist_ok=True)
    with open(Path(a.out) / 'heldout_scores.jsonl', 'w', encoding='utf-8') as h:
        for i, r in enumerate(rows):
            h.write(json.dumps({'record_id': r['record_id'], 'app': r['app'], 'label': r['label'],
                                'unit': units[i], 'label_source': r.get('label_source'), 'slice_sqli': bool(slice_sqli[i]),
                                **{k: (None if np.isnan(v[i]) else round(float(v[i]), 6)) for k, v in scores.items()}}) + '\n')
    (Path(a.out) / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    cols = eval_apps + ['benchmark_sqli_same_class']
    for scope, res in report['results'].items():
        print('\n## %s  (AUROC [95%% CI] / ECE / FP removed at 95%%)' % scope)
        for name, entry in res.items():
            cells = []
            for c in cols:
                e = entry.get(c)
                cells.append('-' if not e else '%.2f %s / %.2f / %s' % (e['auroc'], e['auroc_ci95'], e['ece'],
                                                                       '-' if e['fp_removed_95'] is None else '%.0f%%' % (100 * e['fp_removed_95'])))
            print(name, '|', ' | '.join('%s: %s' % (c, x) for c, x in zip(cols, cells)))


if __name__ == '__main__':
    main()
