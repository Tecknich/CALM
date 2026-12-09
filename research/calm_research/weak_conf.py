"""ZAP confidence as a weak, capped input on top of the constrained per-LLM tree.

  python3 -I weak_conf.py --rows scans/2026-12-08/labeled.jsonl --llm-dir pipeline/out/llm \
      --test scans/juiceshop-rescan/labeled-juiceshop.jsonl --test-llm-dir pipeline/out/llm-juiceshop \
      --out research/out/weak-conf

Background (2026-12-09): with ZAP risk/confidence parsed correctly, the tree leaned on ZAP confidence (435 of 499
training FPs are 'Low'), which mostly says which rule fired, and it overruled confident LLM FALSE_POSITIVE verdicts.
John chose to try confidence as a weak input instead:

  P(TP) = sigmoid(a * logit(p_tree) + b + w * level)

p_tree is the shipped tree (no class flags; constrained.CURATED already leaves out risk/confidence), level is ZAP confidence (Low 0, Medium 1, High 2,
Confirmed 3; unknown 0), and w is capped at --caps (logits per level, 0 means today's tree). a, b and w are fitted
together on the same held-out calibration groups as today's Platt step, with w clipped to [0, cap].
Reported leave-one-app-out per app, on the Benchmark same-class SQLi slice, and on Juice Shop (trained on all apps),
plus the 'override' check: the score of an alert where the LLM says FALSE_POSITIVE at 0.9+ and ZAP says Medium.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import constrained as C  # noqa: E402
import features as F  # noqa: E402

DROP = {'risk_code', 'confidence_code'}


def level(row):
    c = F.code(row.get('confidence'), F.CONF)
    return float(max(c, 1) - 1)


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_adjust(z, lv, y, cap):
    """Logistic regression on [z, lv] by Newton steps, w kept in [0, cap] (a, b free)."""
    a, b, w = 1.0, 0.0, 0.0
    for _ in range(100):
        X = np.column_stack([z, np.ones_like(z)] + ([lv] if cap > 0 else []))
        theta = np.array([a, b] + ([w] if cap > 0 else []))
        p = 1 / (1 + np.exp(-(X @ theta)))
        g = X.T @ (p - y)
        H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-6 * np.eye(len(theta))
        theta = theta - np.linalg.solve(H, g)
        if cap > 0:
            theta[2] = min(max(theta[2], 0.0), cap)
        a, b = theta[0], theta[1]
        w = theta[2] if cap > 0 else 0.0
    return a, b, w


def fit(rows, X, y, lv, cap, seed=7):
    import lightgbm as lgb
    from sklearn.model_selection import GroupShuffleSplit
    groups = np.array([r['group_id'] for r in rows])
    fit_i, cal_i = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed).split(X, y, groups))
    m = lgb.LGBMClassifier(monotone_constraints=[C.MONOTONE.get(n, 0) for n in C.CURATED], **C.LGB)
    m.fit(X[fit_i], y[fit_i], sample_weight=np.array(C.pipeline_weights([rows[i] for i in fit_i])))
    a, b, w = fit_adjust(logit(m.predict_proba(X[cal_i])[:, 1]), lv[cal_i], y[cal_i].astype(float), cap)
    return (lambda Z, L: 1 / (1 + np.exp(-(a * logit(m.predict_proba(Z)[:, 1]) + b + w * L)))), (a, b, w)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--test', required=True)
    ap.add_argument('--test-llm-dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--caps', default='0,0.5,1,2,99')
    a = ap.parse_args(argv)
    C.CURATED[:] = [c for c in C.CURATED if not c.startswith('class_') and c not in DROP]
    caps = [float(c) for c in a.caps.split(',')]
    rows = [r for r in C.load_jsonl(a.rows) if r.get('label') in ('TP', 'FP') and r.get('label_tier') in ('A', 'B')]
    test = [r for r in C.load_jsonl(a.test) if r.get('label') in ('TP', 'FP')]
    y = np.array([int(r['label'] == 'TP') for r in rows])
    yt = np.array([int(r['label'] == 'TP') for r in test])
    apps = np.array([r['app'] for r in rows])
    units = np.array([str(r.get('case_id') or r['group_id']) for r in rows])
    units_t = np.array([str(r.get('case_id') or r['group_id']) for r in test])
    lv, lvt = np.array([level(r) for r in rows]), np.array([level(r) for r in test])
    sqli = np.array([r['app'] == 'benchmark' and r.get('label_source') == 'answer_key' and r.get('cwe_class') == 'sqli' for r in rows])
    eval_apps = [x for x in sorted(set(apps.tolist())) if len(set(y[apps == x].tolist())) == 2 and (y[apps == x] == 1).sum() >= 5]
    report = {'caps': caps, 'curated_features': C.CURATED, 'eval_apps': eval_apps, 'results': {}}
    for llm in C.LLMS:
        preds = {p['record_id']: p for p in C.load_jsonl(Path(a.llm_dir) / llm / 'predictions.jsonl')}
        preds.update({p['record_id']: p for p in C.load_jsonl(Path(a.test_llm_dir) / llm / 'predictions.jsonl')})
        X, Xt = C.curated_matrix(rows, preds), C.curated_matrix(test, preds)
        i = C.CURATED.index('llm_signed')
        for cap in caps:
            held = np.full(len(y), np.nan)
            ws = {}
            for app in eval_apps:
                tr, te = np.where(apps != app)[0], np.where(apps == app)[0]
                f, (_, _, w) = fit([rows[k] for k in tr], X[tr], y[tr], lv[tr], cap)
                held[te] = f(X[te], lv[te])
                ws[app] = round(float(w), 3)
            res = {'w_by_heldout_app': ws, 'heldout_bands': {}}
            for app in eval_apps:
                sel = apps == app
                res['heldout_bands'][app] = {lab: {b: int(((held < .3) if b == 'low' else (held > .7) if b == 'high' else ((held >= .3) & (held <= .7)))[sel & (y == t)].sum())
                                                   for b in ('low', 'medium', 'high')} for lab, t in (('TP', 1), ('FP', 0))}
            for app in eval_apps:
                sel = apps == app
                res[app] = C.metrics(held[sel], y[sel], units[sel])
            res['benchmark_sqli_same_class'] = C.metrics(held[sqli], y[sqli], units[sqli])
            f, (aa, bb, w) = fit(rows, X, y, lv, cap)
            pt = f(Xt, lvt)
            res['juiceshop'] = C.metrics(pt, yt, units_t)
            res['juiceshop']['tp_bands'] = ['low' if p < .3 else 'high' if p > .7 else 'medium' for p, t in zip(pt, yt) if t]
            res['juiceshop']['fp_low'] = int(((pt < .3) & (yt == 0)).sum())
            res['all_apps_fit'] = {'a': round(float(aa), 3), 'b': round(float(bb), 3), 'w': round(float(w), 3)}
            # Override check: LLM says FALSE_POSITIVE at 0.9 on a Medium-confidence alert with typical other features.
            probe = X[(lv == 1) & (X[:, i] <= -0.9)]
            if len(probe):
                res['llm_fp_0.9_zap_medium_median_p'] = round(float(np.median(f(probe, np.ones(len(probe))))), 3)
            report['results']['%s cap=%g' % (llm, cap)] = res
            print('%-7s cap=%-4g w=%5.2f | ' % (llm, cap, w)
                  + ' '.join('%s %.3f/%s' % (k[:5], res[k]['auroc'], '-' if res[k]['fp_removed_95'] is None else '%.2f' % res[k]['fp_removed_95'])
                             for k in eval_apps + ['benchmark_sqli_same_class', 'juiceshop'])
                  + ' | juice ECE %.3f TP %s | LLM-FP@Medium %s' % (res['juiceshop']['ece'], res['juiceshop']['tp_bands'],
                                                                   res.get('llm_fp_0.9_zap_medium_median_p')), flush=True)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
