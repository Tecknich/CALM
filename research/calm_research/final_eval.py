"""Final evaluation of the shipped per-LLM CALM trees (app/engine/calm_trees/*.json).

  python3 -I research/calm_research/final_eval.py --rows scans/2026-12-08/labeled.jsonl --llm-dir pipeline/out/llm \
      --heldout pipeline/out/checkpoint-v5/heldout.jsonl \
      --external juiceshop=scans/juiceshop-rescan/labeled-juiceshop.jsonl=pipeline/out/llm-juiceshop \
      --external nodegoat=scans/nodegoat/labeled-nodegoat.jsonl=pipeline/out/llm-nodegoat \
      --out research/out/final-eval

Two kinds of test, both on rows the scored model never trained on:
  leave-one-app-out  the shipped recipe (constrained.py, no class flags) refitted on every app but one and scored on
                     the one left out. The shipped trees themselves saw all eight apps, so they cannot be used here.
  external apps      the shipped tree files, scored with the engine's own scorer (app/engine/calm_score.py), on apps
                     that are in no training data. The engine's feature path (calm_score.feature_values) is also
                     checked against the research features row by row.
Baselines on the same rows:
  raw_llm       (1 + signed LLM confidence) / 2, no training
  zap_only      pipeline's no-LLM tree (leave-one-app-out scores from the checkpoint; refitted for external apps)
  fallback_528  the teammate's frozen 528-row model as the engine scores it (trained on Benchmark: not held out there)
Per model and app: AUROC with a 95% bootstrap interval over cases, Brier, Brier skill against always predicting the
app's own TP rate, ECE (10 equal-width bins), reliability bins, FPs removed with 95% of TPs kept, and for each
threshold t the share of real alerts with P(TP) < t (missed if everything below t is dismissed) next to the share of
false positives below t (removed).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import constrained as C  # noqa: E402
sys.path.insert(0, str(ROOT / 'app' / 'engine'))
import calm_fallback  # noqa: E402
import calm_score  # noqa: E402
import gbdt  # noqa: E402
import train_per_llm as T  # noqa: E402

CONSTANT = {'confidence_code': -1, 'risk_code': -1}
THRESHOLDS = [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
NAMES = {'opus': 'Claude Opus 5.5', 'gpt': 'GPT-6.2 Astra', 'gemini': 'Gemini 3.8 Flash'}


def reliability(p, y, bins=10):
    out = []
    idx = np.minimum((p * bins).astype(int), bins - 1)
    for b in range(bins):
        sel = idx == b
        if sel.any():
            out.append({'bin': [b / bins, (b + 1) / bins], 'n': int(sel.sum()), 'mean_p': round(float(p[sel].mean()), 4),
                        'tp_rate': round(float(y[sel].mean()), 4)})
    return out


def ece(p, y, bins=10):
    return float(sum(r['n'] * abs(r['mean_p'] - r['tp_rate']) for r in reliability(p, y, bins)) / len(y))


def sweep(p, y):
    tp, fp = p[y == 1], p[y == 0]
    return [{'t': t, 'tp_missed': None if not len(tp) else round(float((tp < t).mean()), 4), 'tp_missed_n': int((tp < t).sum()),
             'fp_removed': None if not len(fp) else round(float((fp < t).mean()), 4), 'fp_removed_n': int((fp < t).sum())}
            for t in THRESHOLDS]


def metrics(p, y, units):
    ok = ~np.isnan(p)
    p, y, units = p[ok], y[ok], units[ok]
    e = {'n': int(len(y)), 'n_tp': int(y.sum()), 'n_fp': int((1 - y).sum()), 'unscored': int((~ok).sum())}
    if not len(y):
        return e
    base = float(y.mean())
    brier = float(np.mean((p - y) ** 2))
    e.update({'brier': round(brier, 4), 'ece': round(ece(p, y), 4), 'reliability': reliability(p, y), 'sweep': sweep(p, y),
              'bands': {k: {'n': int(s.sum()), 'tp': int(y[s].sum())} for k, s in
                        (('low', p < 0.3), ('medium', (p >= 0.3) & (p <= 0.7)), ('high', p > 0.7))}})
    if 0 < base < 1:
        m = gbdt.metrics(p.tolist(), y.tolist())
        e.update({'auroc': round(m['auroc'], 4), 'auroc_ci95': C.boot_auc(p, y, units),
                  'brier_skill': round(1 - brier / (base * (1 - base)), 4), 'fp_removed_95': m['fp_removed_at_95pct_tp_retention']})
    return e


def fallback_scores(fb, rows):
    out = []
    for r in rows:
        v = calm_fallback.classify(fb, T.as_finding(r))['calm_score'].get('p_true_positive')
        out.append(np.nan if v is None else v)
    return np.array(out, dtype=float)


def shipped(tree, X):
    return np.array([calm_score.probability(tree, calm_score.vector(tree, {**CONSTANT, **dict(zip(C.CURATED, x.tolist()))})) for x in X])


def engine_path(tree, rows, preds):
    """The score the add-on would show: features built by the engine from the finding, not by the research code."""
    out = []
    for r in rows:
        p = preds.get(r['record_id'])
        if not p or p.get('outcome') != 'ok' or p.get('verdict') not in calm_score.VERDICTS:
            out.append(np.nan)
            continue
        f = T.as_finding(r)
        out.append(calm_score.probability(tree, calm_score.vector(tree, calm_score.feature_values(f, p))))
    return np.array(out, dtype=float)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--heldout', required=True)
    ap.add_argument('--external', action='append', default=[], help='app=labeled.jsonl=llm-dir[=all-modeled.jsonl], evaluation-only apps')
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    C.CURATED[:] = [c for c in C.CURATED if not c.startswith('class_')]
    trees = calm_score.load()
    # The shipped files also list ZAP risk and confidence, which were constant (-1) in training and are never split on.
    for l in C.LLMS:
        extra = [f for f in trees[l]['features'] if f not in C.CURATED]
        assert set(extra) <= set(CONSTANT) and set(extra) <= set(trees[l]['constant_in_training']), 'shipped trees use other features'
        assert [f for f in trees[l]['features'] if f in C.CURATED] == C.CURATED
    fb = calm_fallback.load()
    rows = [r for r in C.load_jsonl(a.rows) if r.get('label') in ('TP', 'FP') and r.get('label_tier') in ('A', 'B')]
    y = np.array([int(r['label'] == 'TP') for r in rows])
    apps = np.array([r['app'] for r in rows])
    units = np.array([str(r.get('case_id') or r['group_id']) for r in rows])
    held = {h['record_id']: h for h in C.load_jsonl(a.heldout)}
    folds = [x for x in sorted(set(apps.tolist())) if len(set(y[apps == x].tolist())) == 2 and (y[apps == x] == 1).sum() >= 5]
    report = {'train_rows': len(rows), 'apps': {x: {'n': int((apps == x).sum()), 'tp': int(y[apps == x].sum())} for x in sorted(set(apps.tolist()))},
              'loao_folds': folds, 'thresholds': THRESHOLDS, 'loao': {}, 'external': {}, 'shipped_check': {}}
    score_rows = []

    # ---- leave-one-app-out
    sc = {'zap_only': np.array([held.get(r['record_id'], {}).get('baseline', np.nan) for r in rows], dtype=float),
          'fallback_528': fallback_scores(fb, rows)}
    preds_all = {}
    for llm in C.LLMS:
        preds = {p['record_id']: p for p in C.load_jsonl(Path(a.llm_dir) / llm / 'predictions.jsonl')}
        preds_all[llm] = preds
        X = C.curated_matrix(rows, preds)
        sc[llm + ':raw_llm'] = (1 + X[:, C.CURATED.index('llm_signed')]) / 2
        cons = np.full(len(y), np.nan)
        for app in folds:
            tr, te = np.where(apps != app)[0], np.where(apps == app)[0]
            f, _ = C.fit_constrained([rows[i] for i in tr], X[tr], y[tr])
            cons[te] = f(X[te])
        sc[llm + ':tree'] = cons
        # The shipped file reproduces the all-apps refit, and the engine's own features give the same score.
        ref_fn, _ = C.fit_constrained(rows, X, y)
        s, e = shipped(trees[llm], X), engine_path(trees[llm], rows, preds)
        both = ~np.isnan(e)
        report['shipped_check'][llm] = {'max_diff_file_vs_refit': float(np.max(np.abs(s - ref_fn(X)))),
                                        'max_diff_engine_features_vs_research': float(np.max(np.abs(s[both] - e[both]))),
                                        'rows_differing_over_1e-6': int((np.abs(s[both] - e[both]) > 1e-6).sum()), 'rows': int(both.sum())}
        print('  %s folds done' % llm, flush=True)
    in_fold = np.isin(apps, folds)
    for name, p in sc.items():
        entry = {app: metrics(p[apps == app], y[apps == app], units[apps == app]) for app in folds}
        entry['pooled'] = metrics(p[in_fold], y[in_fold], units[in_fold])
        report['loao'][name] = entry
    for i, r in enumerate(rows):
        score_rows.append({'set': 'loao', 'record_id': r['record_id'], 'app': r['app'], 'label': r['label'], 'unit': units[i],
                           'cwe_class': r.get('cwe_class'), 'label_rule': r.get('label_rule'),
                           **{k: (None if np.isnan(v[i]) else round(float(v[i]), 6)) for k, v in sc.items()}})

    # ---- external apps, shipped tree files
    base_tr = [T.base_features(T.as_finding(r)) for r in rows]
    zap_model = T.train_calibrated(rows, base_tr) if a.external else None
    for spec in a.external:
        parts = spec.split('=')
        app, path, llm_dir = parts[:3]
        test = [r for r in C.load_jsonl(path) if r.get('label') in ('TP', 'FP')]
        assert not {r['app'] for r in test} & set(apps.tolist()), 'external app is in the training rows'
        yt = np.array([int(r['label'] == 'TP') for r in test])
        ut = np.array([str(r.get('case_id') or r['group_id']) for r in test])
        es = {'zap_only': np.array([gbdt.calibrated(zap_model, T.base_features(T.as_finding(r))) for r in test]),
              'fallback_528': fallback_scores(fb, test)}
        info = {'rows': len(test), 'tp': int(yt.sum()), 'fp': int((1 - yt).sum()), 'cases': len(set(ut.tolist())), 'llm': {}, 'models': {}}
        for llm in C.LLMS:
            preds = {p['record_id']: p for p in C.load_jsonl(Path(llm_dir) / llm / 'predictions.jsonl')}
            X = C.curated_matrix(test, preds)
            es[llm + ':raw_llm'] = (1 + X[:, C.CURATED.index('llm_signed')]) / 2
            es[llm + ':tree'] = shipped(trees[llm], X)
            e = engine_path(trees[llm], test, preds)
            both = ~np.isnan(e)
            verdicts = [(preds.get(r['record_id']) or {}).get('verdict') if (preds.get(r['record_id']) or {}).get('outcome') == 'ok' else 'NO_ANSWER' for r in test]
            info['llm'][llm] = {'verdicts_tp_rows': {v: int(sum(1 for x, t in zip(verdicts, yt) if x == v and t)) for v in sorted(set(verdicts))},
                                'verdicts_fp_rows': {v: int(sum(1 for x, t in zip(verdicts, yt) if x == v and not t)) for v in sorted(set(verdicts))},
                                'max_diff_engine_features_vs_research': float(np.max(np.abs(es[llm + ':tree'][both] - e[both]))) if both.any() else None}
        for name, p in es.items():
            info['models'][name] = metrics(np.asarray(p, dtype=float), yt, ut)
        # Alerts left UNLABELED (judgment calls): no metric, just what each shipped tree says about them.
        if len(parts) > 3:
            un = [r for r in C.load_jsonl(parts[3]) if r.get('label') not in ('TP', 'FP')]
            info['unlabeled'] = {}
            for llm in C.LLMS:
                preds = {p['record_id']: p for p in C.load_jsonl(Path(llm_dir) / llm / 'predictions.jsonl')}
                ps = shipped(trees[llm], C.curated_matrix(un, preds))
                for r, v in zip(un, ps):
                    d = info['unlabeled'].setdefault(r.get('label_rule') or '', {}).setdefault(llm, {'n': 0, 'scores': [], 'verdicts': {}})
                    d['n'] += 1
                    d['scores'].append(round(float(v), 3))
                    vd = (preds.get(r['record_id']) or {}).get('verdict') or 'NO_ANSWER'
                    d['verdicts'][vd] = d['verdicts'].get(vd, 0) + 1
        report['external'][app] = info
        for i, r in enumerate(test):
            score_rows.append({'set': 'external', 'record_id': r['record_id'], 'app': r['app'], 'label': r['label'], 'unit': ut[i],
                               'cwe_class': r.get('cwe_class'), 'label_rule': r.get('label_rule'),
                               **{k: (None if np.isnan(v[i]) else round(float(v[i]), 6)) for k, v in es.items()}})

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    with open(out / 'scores.jsonl', 'w', encoding='utf-8') as h:
        for s in score_rows:
            h.write(json.dumps(s) + '\n')
    plots(report, out)

    def line(name, e):
        s = {x['t']: x for x in e.get('sweep', [])}
        return '%-18s n=%4d tp=%4d AUROC %s %s Brier %.3f skill %s ECE %.3f | miss@.3 %s rm@.3 %s | miss@.5 %s rm@.5 %s' % (
            name, e['n'], e['n_tp'], e.get('auroc'), e.get('auroc_ci95'), e['brier'], e.get('brier_skill'), e['ece'],
            s[0.3]['tp_missed'], s[0.3]['fp_removed'], s[0.5]['tp_missed'], s[0.5]['fp_removed'])
    for app in folds + ['pooled']:
        print('\n## LOAO', app)
        for name in report['loao']:
            print(line(name, report['loao'][name][app]))
    for app, info in report['external'].items():
        print('\n## external', app, info['llm'])
        for name, e in info['models'].items():
            print(line(name, e))
    print('\nshipped check', json.dumps(report['shipped_check']))


def plots(report, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    col = {'opus': '#2a78d6', 'gpt': '#d6722a', 'gemini': '#3a9b6a'}
    panels = [('Leave-one-app-out, pooled', {l: report['loao'][l + ':tree']['pooled'] for l in C.LLMS})]
    panels += [('%s (shipped trees)' % app, {l: info['models'][l + ':tree'] for l in C.LLMS}) for app, info in report['external'].items()]
    fig, axes = plt.subplots(1, len(panels), figsize=(5 * len(panels), 4.6), squeeze=False)
    for ax, (title, ms) in zip(axes[0], panels):
        ax.plot([0, 1], [0, 1], color='#999999', lw=1, ls='--')
        for l, e in ms.items():
            r = e.get('reliability', [])
            # One dot per score bin, sized by how many alerts fall in it. No connecting line: most bins hold few alerts.
            ax.scatter([x['mean_p'] for x in r], [x['tp_rate'] for x in r], s=[14 + 420 * x['n'] / e['n'] for x in r], color=col[l],
                       alpha=0.75, edgecolors='white', linewidths=0.8, label='%s (ECE %.2f)' % (NAMES[l], e['ece']))
        ax.set_title(title, fontsize=11)
        ax.set_xlabel('CALM score: predicted P(real)')
        ax.set_ylabel('Share that are real')
        ax.set_xlim(0, 1); ax.set_ylim(0, 1.02); ax.legend(fontsize=8, loc='upper left', frameon=False, markerscale=0.5)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(out / 'reliability.png', dpi=160); plt.close(fig)

    fig, axes = plt.subplots(1, len(panels), figsize=(5 * len(panels), 4.6), squeeze=False)
    for ax, (title, ms) in zip(axes[0], panels):
        for l, e in ms.items():
            s = e.get('sweep', [])
            ax.plot([x['t'] for x in s], [100 * (x['tp_missed'] or 0) for x in s], color=col[l], lw=2, label='%s: real alerts missed' % NAMES[l])
            ax.plot([x['t'] for x in s], [100 * (x['fp_removed'] or 0) for x in s], color=col[l], lw=1.2, ls=':', label='%s: false positives removed' % NAMES[l])
        ax.axvline(0.3, color='#999999', lw=1, ls='--')
        ax.set_title(title, fontsize=11)
        ax.set_xlabel('Dismiss every alert scoring below this')
        ax.set_ylabel('% of alerts of that kind')
        ax.set_ylim(0, 102); ax.legend(fontsize=7, frameon=False)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(out / 'miss_rate.png', dpi=160); plt.close(fig)


if __name__ == '__main__':
    main()
