"""Checkpoint report: leave-one-app-out results for the baseline and each per-LLM model, with bootstrap intervals.

Uses the same training code as train_per_llm.py (weights, group-safe calibration split, tier rules) and adds:
  * held-out scores per row (heldout.jsonl), so any metric can be recomputed later
  * 95% intervals from a cluster bootstrap over case_id (group_id if absent) within each held-out app: cases,
    not rows, are resampled, because alerts on one test case or page are not independent. Train/test
    separation still comes from the leave-one-app-out split.
  * a paired difference against the baseline on the same resamples

Usage:
  python3 -I pipeline/checkpoint.py --rows scans/<date>/labeled.jsonl --out pipeline/out/checkpoint
"""
import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gbdt  # noqa: E402
import train_per_llm as T  # noqa: E402

METRICS = ('auroc', 'brier', 'fp_removed_at_95pct_tp_retention')


def heldout_scores(rows, X, held):
    train = [i for i, r in enumerate(rows) if r['app'] != held and r['label_tier'] in T.TIER_WEIGHT]
    test = [i for i, r in enumerate(rows) if r['app'] == held]
    if not test or len({rows[i]['app'] for i in train}) < 2:
        return None
    T.validate_groups([rows[i]['group_id'] for i in train], [rows[i]['group_id'] for i in test])
    model = T.train_calibrated([rows[i] for i in train], [X[i] for i in train])
    return {rows[i]['record_id']: gbdt.calibrated(model, X[i]) for i in test}


def metric_values(ids, scores, label):
    p = [scores[i] for i in ids]
    y = [label[i] for i in ids]
    m = gbdt.metrics(p, y)
    return {k: m[k] for k in METRICS}


def interval(values):
    values = sorted(v for v in values if v is not None)
    if len(values) < 50:
        return None
    return [round(values[int(0.025 * (len(values) - 1))], 3), round(values[int(0.975 * (len(values) - 1))], 3)]


def bootstrap(ids_by_group, models, label, reps, seed):
    """models: {name: scores}. Returns per-model intervals and paired differences against the baseline."""
    rng = random.Random(seed)
    groups = sorted(ids_by_group)
    draws = {name: {k: [] for k in METRICS} for name in models}
    diffs = {name: {k: [] for k in METRICS} for name in models if name != 'baseline'}
    for _ in range(reps):
        ids = [i for g in (rng.choice(groups) for _ in groups) for i in ids_by_group[g]]
        if len({label[i] for i in ids}) < 2:
            continue
        values = {name: metric_values(ids, scores, label) for name, scores in models.items()}
        for name, v in values.items():
            for k in METRICS:
                draws[name][k].append(v[k])
                if name in diffs and v[k] is not None and values['baseline'][k] is not None:
                    diffs[name][k].append(v[k] - values['baseline'][k])
    return ({n: {k: interval(d[k]) for k in METRICS} for n, d in draws.items()},
            {n: {k: interval(d[k]) for k in METRICS} for n, d in diffs.items()})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--rows', required=True)
    parser.add_argument('--predictions', default=str(HERE / 'out' / 'llm'))
    parser.add_argument('--out', default=str(HERE / 'out' / 'checkpoint'))
    parser.add_argument('--config', default=str(HERE / 'models.json'))
    parser.add_argument('--reps', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=20261208)
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    rows = T.load_rows(args.rows)
    label = {r['record_id']: 1 if r['label'] == 'TP' else 0 for r in rows}
    base = [T.base_features(T.as_finding(r)) for r in rows]
    features = {'baseline': base}
    for key in config['llms']:
        preds = T.load_predictions(Path(args.predictions) / key)
        features[key] = [b + T.llm_vector(preds.get(r['record_id'])) for b, r in zip(base, rows)]
    apps = sorted({r['app'] for r in rows})
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {'rows_sha256': hashlib.sha256(Path(args.rows).read_bytes()).hexdigest(), 'rows': len(rows),
              'bootstrap': {'reps': args.reps, 'unit': 'case_id (else group_id) within held-out app', 'seed': args.seed},
              'models': {k: config['llms'][k]['model'] for k in config['llms']}, 'apps': {}}
    heldout = []
    for app in apps:
        test_ids = [r['record_id'] for r in rows if r['app'] == app]
        n_fp = sum(1 for i in test_ids if label[i] == 0)
        entry = {'n': len(test_ids), 'n_fp': n_fp}
        if n_fp == 0 or n_fp == len(test_ids):
            entry['note'] = 'Only one class in this app: AUROC and FP removal are undefined.'
        scores = {}
        for name, X in features.items():
            s = heldout_scores(rows, X, app)
            if s is None:
                entry['note'] = 'Too few other labeled apps to train without this one.'
                break
            scores[name] = s
        if len(scores) == len(features):
            entry['point'] = {name: metric_values(test_ids, s, label) for name, s in scores.items()}
            if 0 < n_fp < len(test_ids):
                by_group = {}
                for r in rows:
                    if r['app'] == app:
                        by_group.setdefault(r.get('case_id') or r['group_id'], []).append(r['record_id'])
                entry['groups'] = len(by_group)
                entry['ci95'], entry['diff_vs_baseline_ci95'] = bootstrap(by_group, scores, label, args.reps, args.seed)
            for rid in test_ids:
                heldout.append({'record_id': rid, 'app': app, 'label': 'TP' if label[rid] else 'FP',
                                **{name: round(s[rid], 6) for name, s in scores.items()}})
        report['apps'][app] = entry
        print(json.dumps({app: {k: entry.get(k) for k in ('n', 'n_fp', 'groups', 'note')}}), flush=True)
    with open(out / 'heldout.jsonl', 'w', encoding='utf-8') as handle:
        for item in heldout:
            handle.write(json.dumps(item) + '\n')
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
