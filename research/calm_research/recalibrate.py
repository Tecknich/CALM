"""Per-app recalibration: how many labeled alerts from a new app make the probabilities trustworthy?

  python3 -I recalibrate.py --scores research/out/constrained-v5-noclass/heldout_scores.jsonl --out research/out/recalibration-v5

Input: held-out scores from constrained.py. Each app's scores came from a model that never saw that app, already
calibrated globally on the training apps.
For each held-out app, each model and each sample size n (0 = global calibration only, then 10, 25, 50, 100):
  repeat 300 times:
    draw whole cases (case_id, else group_id) from the app at random until n labeled alerts are collected
    refit a calibrator on those n alerts only
    score ECE (10 bins) and Brier on every alert of that app whose case was NOT drawn (no leakage between the two)
  report the median and the 2.5-97.5 percentile range over the 300 draws
Calibrator: logistic recalibration of the global probability, a*logit(p) + b, with a Gaussian prior centred on
"no change" (a=1, b=0; prior precision 1). Small or one-class samples therefore move the global calibration only a
little, and larger samples take over. Sample sizes that would leave fewer than 40 test alerts are skipped.
"""
import argparse
import json
from pathlib import Path

import numpy as np

MODELS = ['zap_baseline', 'opus:constrained', 'gpt:constrained', 'gemini:constrained']
SIZES = [0, 10, 25, 50, 100]
REPS = 300
PRIOR = 1.0


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_recal(z, y, prior=PRIOR, iters=200):
    """MAP logistic regression on [z, 1] with prior N((1, 0), 1/prior). Newton steps."""
    w = np.array([1.0, 0.0])
    mu = np.array([1.0, 0.0])
    X = np.column_stack([z, np.ones_like(z)])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        g = X.T @ (p - y) + prior * (w - mu)
        H = (X * (p * (1 - p))[:, None]).T @ X + prior * np.eye(2)
        step = np.linalg.solve(H, g)
        step *= min(1.0, 1.0 / max(np.abs(step).max(), 1e-12))  # damped Newton: no step larger than 1
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def ece(p, y, bins=10):
    idx = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(total)


def draw_cases(units, n, rng):
    order = rng.permutation(np.unique(units))
    picked, count = [], 0
    for u in order:
        if count >= n:
            break
        picked.append(u)
        count += int((units == u).sum())
    return np.isin(units, picked)


def run(rows, model, app, n, rng):
    sel = [r for r in rows if r['app'] == app and r.get(model) is not None]
    p = np.array([r[model] for r in sel])
    y = np.array([int(r['label'] == 'TP') for r in sel])
    units = np.array([r['unit'] for r in sel])
    if n == 0:
        return [ece(p, y)], [float(np.mean((p - y) ** 2))], len(sel)
    eces, briers = [], []
    for _ in range(REPS):
        cal = draw_cases(units, n, rng)
        test = ~cal
        if test.sum() < 40:
            return None, None, 0
        w = fit_recal(logit(p[cal]), y[cal])
        q = 1 / (1 + np.exp(-(w[0] * logit(p[test]) + w[1])))
        eces.append(ece(q, y[test]))
        briers.append(float(np.mean((q - y[test]) ** 2)))
    return eces, briers, int(test.sum())


def summary(v):
    return {'median': round(float(np.median(v)), 3), 'p2_5': round(float(np.percentile(v, 2.5)), 3),
            'p97_5': round(float(np.percentile(v, 97.5)), 3)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--scores', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    rows = [json.loads(l) for l in open(a.scores, encoding='utf-8') if l.strip()]
    apps = [x for x in sorted({r['app'] for r in rows})
            if {r['label'] for r in rows if r['app'] == x} == {'TP', 'FP'} and sum(r['app'] == x for r in rows) >= 50]
    rng = np.random.default_rng(20261209)
    out = {'reps': REPS, 'prior_precision': PRIOR, 'sizes': SIZES, 'apps': {}}
    for app in apps:
        n_rows = sum(r['app'] == app for r in rows)
        fp_rate = sum(r['app'] == app and r['label'] == 'FP' for r in rows) / n_rows
        out['apps'][app] = {'rows': n_rows, 'fp_rate': round(fp_rate, 3), 'models': {}}
        for model in MODELS:
            res = {}
            for n in SIZES:
                e, b, n_test = run(rows, model, app, n, rng)
                if e is None:
                    continue
                res[str(n)] = {'ece': summary(e), 'brier': summary(b), 'test_rows': n_test,
                               'share_draws_ece_below_0.05': round(float(np.mean(np.array(e) < 0.05)), 3)}
            out['apps'][app]['models'][model] = res
        print('  %s done' % app, flush=True)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / 'report.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    for app, d in out['apps'].items():
        print('\n%s (%d rows, FP rate %.0f%%)' % (app, d['rows'], 100 * d['fp_rate']))
        for model, res in d['models'].items():
            print('  %-20s' % model + ' | '.join('n=%s ECE %.3f [%.3f-%.3f] Brier %.3f' % (
                n, v['ece']['median'], v['ece']['p2_5'], v['ece']['p97_5'], v['brier']['median']) for n, v in res.items()))


if __name__ == '__main__':
    main()
