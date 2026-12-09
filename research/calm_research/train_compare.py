"""Compare LightGBM, XGBoost and pipeline/gbdt.py on the same labeled rows, with calibration and reliability curves.

  python3 -I train_compare.py --rows ../data/labeled.jsonl --out ../out/baseline

Evaluation (both reported, never mixed):
  leave_one_app_out   train on every other labeled app, test on the held-out app (the honest number)
  grouped_kfold       5-fold StratifiedGroupKFold over group_id across all labeled apps (in-distribution, optimistic)
Within every training split, trees are fitted on ~80% of groups and the calibrator on the other ~20%
(isotonic at 500+ calibration rows, Platt below, same rule as pipeline/train_per_llm.py).
Class/app weighting reuses pipeline's weights(): equal weight per app, TP and FP balanced within each app.
The calibrator is fitted unweighted, so probabilities follow the training apps' real TP rate.
Label tiers: A weight 1, B weight 0.5 for training; tests are scored on tier A and B rows.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, log_loss
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import features as F  # noqa: E402  (also puts pipeline/ and the prototype on sys.path)
import gbdt  # noqa: E402
from phase2 import validate_groups  # noqa: E402
from train_per_llm import TIER_WEIGHT, weights as pipeline_weights  # noqa: E402

MODELS = ['lightgbm', 'xgboost', 'pipeline_gbdt']
LGB_PARAMS = dict(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=20, subsample=0.8,
                  subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1, random_state=7)
XGB_PARAMS = dict(n_estimators=300, learning_rate=0.05, max_depth=4, min_child_weight=2, subsample=0.8,
                  colsample_bytree=0.8, reg_lambda=1.0, tree_method='hist', random_state=7)


def load(path):
    rows = []
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                r = json.loads(line)
                if r.get('label') in ('TP', 'FP') and r.get('label_tier') in TIER_WEIGHT:
                    rows.append(r)
    return rows


def fit_raw(kind, X, y, w, names):
    if kind == 'lightgbm':
        import lightgbm as lgb
        m = lgb.LGBMClassifier(**LGB_PARAMS)
        cat = [names.index(c) for c in F.CATEGORICAL if c in names]
        m.fit(X, y, sample_weight=w, categorical_feature=cat or 'auto')
        return lambda Z: m.predict_proba(Z)[:, 1], m
    if kind == 'xgboost':
        import xgboost as xgb
        m = xgb.XGBClassifier(**XGB_PARAMS)
        m.fit(X, y, sample_weight=w)
        return lambda Z: m.predict_proba(Z)[:, 1], m
    if kind == 'pipeline_gbdt':
        model = gbdt.fit(X.tolist(), y.tolist(), w.tolist(), **{'n_trees': 300, 'learning_rate': 0.05, 'max_depth': 3,
                                                                'min_leaf_weight': 5.0, 'l2': 1.0, 'bins': 32})
        return lambda Z: np.array([gbdt.raw_score(model, z) for z in Z.tolist()]), model
    raise ValueError(kind)


def fit_calibrator(scores, y):
    if len(set(y.tolist())) < 2:
        return 'none', lambda s: s
    if len(y) >= 500:
        iso = IsotonicRegression(out_of_bounds='clip', y_min=0.0, y_max=1.0).fit(scores, y)
        return 'isotonic', iso.predict
    z = np.log(np.clip(scores, 1e-9, 1 - 1e-9) / np.clip(1 - scores, 1e-9, 1))
    lr = LogisticRegression(C=1e6).fit(z.reshape(-1, 1), y)
    return 'platt', lambda s: lr.predict_proba(np.log(np.clip(s, 1e-9, 1 - 1e-9) / np.clip(1 - s, 1e-9, 1)).reshape(-1, 1))[:, 1]


def train_calibrated(kind, rows, X, y, names, seed=7):
    groups = np.array([r['group_id'] for r in rows])
    fit_i, cal_i = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed).split(X, y, groups))
    validate_groups(groups[fit_i].tolist(), groups[cal_i].tolist())
    w = np.array(pipeline_weights([rows[i] for i in fit_i]))
    raw, model = fit_raw(kind, X[fit_i], y[fit_i], w, names)
    method, cal = fit_calibrator(raw(X[cal_i]), y[cal_i])
    return raw, (lambda Z: cal(raw(Z))), {'calibration': method, 'fit_rows': len(fit_i), 'cal_rows': len(cal_i)}, model


def score_block(p, y):
    m = gbdt.metrics(p.tolist(), y.tolist())
    both = len(set(y.tolist())) == 2
    m['pr_auc_tp'] = float(average_precision_score(y, p)) if both else None
    m['log_loss'] = float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1]))
    m['tp_rate'] = float(y.mean())
    if both:
        frac, mean = calibration_curve(y, p, n_bins=10, strategy='uniform')
        m['reliability'] = {'mean_predicted': mean.round(4).tolist(), 'fraction_tp': frac.round(4).tolist()}
    return m


def evaluate_split(kind, rows, X, y, names, train_i, test_i):
    raw, cal, info, _ = train_calibrated(kind, [rows[i] for i in train_i], X[train_i], y[train_i], names)
    return {**info, 'test_rows': len(test_i), 'raw': score_block(raw(X[test_i]), y[test_i]),
            'calibrated': score_block(cal(X[test_i]), y[test_i])}, raw(X[test_i]), cal(X[test_i])


def run(rows, feature_set, models, out, train_sources=None, test_sources=None):
    """train_sources / test_sources: label_source values allowed on each side (None = all)."""
    def ok(r, allowed):
        return allowed is None or r.get('label_source') in allowed
    Xl, names = F.build(rows, feature_set)
    X = np.array(Xl, dtype=float)
    y = np.array([1 if r['label'] == 'TP' else 0 for r in rows])
    apps = sorted({r['app'] for r in rows})
    report = {'feature_set': feature_set, 'features': names, 'rows': len(rows),
              'by_app': {a: {'rows': sum(r['app'] == a for r in rows), 'tp': sum(r['app'] == a and r['label'] == 'TP' for r in rows),
                             'tier_b': sum(r['app'] == a and r['label_tier'] == 'B' for r in rows)} for a in apps},
              'models': {}}
    curves = {}
    for kind in models:
        entry = {'leave_one_app_out': {}, 'grouped_kfold': {}}
        for held in apps:
            train_i = np.array([i for i, r in enumerate(rows) if r['app'] != held and ok(r, train_sources)])
            test_i = np.array([i for i, r in enumerate(rows) if r['app'] == held and ok(r, test_sources)])
            if len(test_i) == 0:
                continue
            if len(train_i) == 0 or len(set(y[train_i].tolist())) < 2:
                entry['leave_one_app_out'][held] = {'skipped': 'training side has one class or no rows'}
                continue
            res, praw, pcal = evaluate_split(kind, rows, X, y, names, train_i, test_i)
            cls = np.array([F.ALIAS.get(rows[i].get('cwe_class'), rows[i].get('cwe_class')) for i in test_i])
            res['by_class'] = {c: score_block(pcal[cls == c], y[test_i][cls == c]) for c in sorted(set(cls.tolist()))}
            entry['leave_one_app_out'][held] = res
            curves[(kind, 'loao:' + held)] = (y[test_i], praw, pcal)
        groups = np.array([r['group_id'] for r in rows])
        oof_raw, oof_cal = np.zeros(len(y)), np.zeros(len(y))
        scored = np.zeros(len(y), dtype=bool)
        for train_i, test_i in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=7).split(X, y, groups):
            train_i = np.array([i for i in train_i if ok(rows[i], train_sources)])
            test_i = np.array([i for i in test_i if ok(rows[i], test_sources)])
            if len(test_i) == 0:
                continue
            scored[test_i] = True
            validate_groups(groups[train_i].tolist(), groups[test_i].tolist())
            raw, cal, _, _ = train_calibrated(kind, [rows[i] for i in train_i], X[train_i], y[train_i], names)
            oof_raw[test_i], oof_cal[test_i] = raw(X[test_i]), cal(X[test_i])
        m = scored
        entry['grouped_kfold'] = {'raw': score_block(oof_raw[m], y[m]), 'calibrated': score_block(oof_cal[m], y[m]),
                                  'by_app': {a: score_block(oof_cal[m & (np.array([r['app'] for r in rows]) == a)],
                                                            y[m & (np.array([r['app'] for r in rows]) == a)])
                                             for a in apps if (m & (np.array([r['app'] for r in rows]) == a)).any()}}
        curves[(kind, 'grouped_kfold')] = (y[m], oof_raw[m], oof_cal[m])
        report['models'][kind] = entry
        print('  %s/%s done' % (feature_set, kind), flush=True)
    plot(curves, Path(out) / ('reliability_%s.png' % feature_set), feature_set)
    return report


def plot(curves, path, title):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    evals = sorted({e for _, e in curves})
    kinds = sorted({k for k, _ in curves}, key=MODELS.index)
    fig, axes = plt.subplots(len(kinds), len(evals), figsize=(4.2 * len(evals), 4 * len(kinds)), squeeze=False)
    for i, k in enumerate(kinds):
        for j, e in enumerate(evals):
            ax = axes[i][j]
            ax.plot([0, 1], [0, 1], color='#999999', lw=1, ls='--')
            if (k, e) in curves:
                yt, pr, pc = curves[(k, e)]
                for p, lab, col in ((pr, 'raw', '#c8553d'), (pc, 'calibrated', '#2f6690')):
                    if len(set(yt.tolist())) == 2:
                        frac, mean = calibration_curve(yt, p, n_bins=10)
                        ax.plot(mean, frac, marker='o', ms=3, color=col, label=lab)
            ax.set_title('%s | %s' % (k, e), fontsize=9)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_xlabel('mean predicted P(TP)', fontsize=8)
            ax.set_ylabel('observed TP rate', fontsize=8)
            ax.legend(fontsize=7, loc='upper left')
    fig.suptitle('Reliability curves, feature set %s' % title)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--rows', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--models', default='lightgbm,xgboost,pipeline_gbdt')
    p.add_argument('--feature-sets', default='base14,zapmeta')
    p.add_argument('--train-sources', default='', help='comma list of label_source values to train on (default all)')
    p.add_argument('--test-sources', default='', help='comma list of label_source values to score (default all)')
    a = p.parse_args(argv)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    rows = load(a.rows)
    full = {}
    for fs in a.feature_sets.split(','):
        full[fs] = run(rows, fs, a.models.split(','), a.out, set(a.train_sources.split(',')) if a.train_sources else None,
                       set(a.test_sources.split(',')) if a.test_sources else None)
    (Path(a.out) / 'report.json').write_text(json.dumps(full, indent=1), encoding='utf-8')
    full['_sources'] = {'train': a.train_sources or 'all', 'test': a.test_sources or 'all'}
    (Path(a.out) / 'report.json').write_text(json.dumps(full, indent=1), encoding='utf-8')
    for fs, rep in ((k, v) for k, v in full.items() if not k.startswith('_')):
        for kind, e in rep['models'].items():
            line = {held: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r['calibrated'].items()
                           if k in ('auroc', 'brier', 'ece_10bin', 'fp_removed_at_95pct_tp_retention')}
                    for held, r in e['leave_one_app_out'].items() if 'calibrated' in r}
            kf = {k: round(v, 3) for k, v in e['grouped_kfold']['calibrated'].items()
                  if k in ('auroc', 'brier', 'ece_10bin', 'fp_removed_at_95pct_tp_retention') and v is not None}
            print(fs, kind, 'LOAO', json.dumps(line), 'KFOLD', json.dumps(kf))


if __name__ == '__main__':
    main()
