"""Train one calibrated boosted-tree false-positive model per LLM, plus a no-LLM baseline.

Inputs:
  --rows         labeled calm-label/1 JSONL (label TP/FP/UNLABELED, label_tier A/B/C, app, group_id)
  --predictions  out dir of llm_runner.py (one subfolder per LLM, each with predictions.jsonl)
Outputs, per model name (baseline, opus, gpt, gemini) under --out:
  model.json    trees in the phase2.predict() format + calibration + provenance
  report.json   leave-one-app-out metrics per held-out app and per CWE class

Rules (from the dataset pipeline spec):
  * tier C rows are never trained on; tier B rows get weight 0.5
  * every app contributes equal total weight, and TP/FP are balanced within each app
  * train and test never share a group_id (phase2.validate_groups is called on every split)
  * calibration is fitted on held-out groups only (isotonic, or Platt below 500 rows)
"""
import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'app' / 'engine' / 'prototype'))
import gbdt  # noqa: E402
from prototype_core import FEATURES as BASE_FEATURES, features as base_features  # noqa: E402
from phase2 import validate_groups  # noqa: E402

LLM_FEATURES = ['llm_tp', 'llm_fp', 'llm_uncertain', 'llm_confidence', 'llm_signed_confidence', 'llm_no_answer']
TIER_WEIGHT = {'A': 1.0, 'B': 0.5}
PARAMS = {'n_trees': 300, 'learning_rate': 0.05, 'max_depth': 3, 'min_leaf_weight': 5.0, 'l2': 1.0, 'bins': 32}


def as_finding(row):
    """Map a calm-label/1 row onto the finding shape prototype_core.features() expects."""
    trigger = row.get('trigger')
    if trigger is None and row.get('response_header') is not None:
        trigger = {'requestHeader': row.get('request_header', ''), 'requestBody': row.get('request_body', ''),
                   'responseHeader': row.get('response_header', ''), 'responseBody': row.get('response_body', '')}
    return {'method': row.get('method', ''), 'attack': row.get('attack', ''), 'evidence': row.get('evidence', ''),
            'trigger': trigger, 'raw_alert': row.get('raw_alert', {})}


def llm_vector(prediction):
    if not prediction or prediction.get('outcome') != 'ok':
        return [0, 0, 0, 0.0, 0.0, 1]
    v, c = prediction['verdict'], float(prediction['confidence'])
    signed = c if v == 'TRUE_POSITIVE' else -c if v == 'FALSE_POSITIVE' else 0.0
    return [int(v == 'TRUE_POSITIVE'), int(v == 'FALSE_POSITIVE'), int(v == 'UNCERTAIN'), c, signed, 0]


def load_rows(path):
    rows = []
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                if row.get('label') in ('TP', 'FP'):
                    rows.append(row)
    return rows


def load_predictions(folder):
    path = Path(folder) / 'predictions.jsonl'
    out = {}
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                p = json.loads(line)
                out[p['record_id']] = p
    return out


def weights(rows):
    """Equal total weight per app; TP and FP balanced within each app; tier multiplier on top."""
    by = {}
    for r in rows:
        by.setdefault((r['app'], r['label']), 0.0)
        by[(r['app'], r['label'])] += TIER_WEIGHT[r['label_tier']]
    w = []
    for r in rows:
        w.append(TIER_WEIGHT[r['label_tier']] / by[(r['app'], r['label'])])
    total = sum(w)
    return [wi * len(w) / total for wi in w]


def split_groups(rows, share, seed):
    groups = sorted({r['group_id'] for r in rows})
    rng = random.Random(seed)
    rng.shuffle(groups)
    k = max(1, int(round(len(groups) * share)))
    return set(groups[:k])


def train_calibrated(rows, X, seed=7):
    """Fit trees on ~80% of groups, calibration on the other ~20%."""
    cal_groups = split_groups(rows, 0.2, seed)
    fit_i = [i for i, r in enumerate(rows) if r['group_id'] not in cal_groups]
    cal_i = [i for i, r in enumerate(rows) if r['group_id'] in cal_groups]
    validate_groups([rows[i]['group_id'] for i in fit_i], [rows[i]['group_id'] for i in cal_i])
    y = [1 if r['label'] == 'TP' else 0 for r in rows]
    w_fit = weights([rows[i] for i in fit_i])
    model = gbdt.fit([X[i] for i in fit_i], [y[i] for i in fit_i], w_fit, **PARAMS)
    cal_rows = [rows[i] for i in cal_i]
    w_cal = weights(cal_rows) if len({r['label'] for r in cal_rows}) == 2 else [1.0] * len(cal_rows)
    scores = [gbdt.raw_score(model, X[i]) for i in cal_i]
    labels = [y[i] for i in cal_i]
    if len(cal_i) >= 500:
        model['calibration'] = dict(gbdt.fit_isotonic(scores, labels, w_cal), method='isotonic', rows=len(cal_i))
    else:
        model['calibration'] = dict(gbdt.fit_platt(scores, labels, w_cal), method='platt', rows=len(cal_i))
    return model


def evaluate(rows, X, apps):
    """Leave-one-app-out. Tier C rows are scored when their app is held out but never trained on."""
    report = {}
    for held in apps:
        train = [i for i, r in enumerate(rows) if r['app'] != held and r['label_tier'] in TIER_WEIGHT]
        test = [i for i, r in enumerate(rows) if r['app'] == held]
        if not test or len({rows[i]['app'] for i in train}) < 2:
            continue
        try:
            validate_groups([rows[i]['group_id'] for i in train], [rows[i]['group_id'] for i in test])
        except ValueError as error:
            report[held] = {'skipped': str(error)}
            continue
        model = train_calibrated([rows[i] for i in train], [X[i] for i in train])
        p = [gbdt.calibrated(model, X[i]) for i in test]
        y = [1 if rows[i]['label'] == 'TP' else 0 for i in test]
        entry = {'overall': gbdt.metrics(p, y), 'by_cwe_class': {}}
        for cls in sorted({rows[i].get('cwe_class', 'unknown') for i in test}):
            sel = [k for k, i in enumerate(test) if rows[i].get('cwe_class', 'unknown') == cls]
            entry['by_cwe_class'][cls] = gbdt.metrics([p[k] for k in sel], [y[k] for k in sel])
        report[held] = entry
    return report


def build(name, rows, X, feature_names, provenance, out):
    folder = Path(out) / name
    folder.mkdir(parents=True, exist_ok=True)
    apps = sorted({r['app'] for r in rows})
    report = evaluate(rows, X, apps)
    trainable = [i for i, r in enumerate(rows) if r['label_tier'] in TIER_WEIGHT]
    model = train_calibrated([rows[i] for i in trainable], [X[i] for i in trainable])
    model.update({'status': 'EXPERIMENTAL_PER_LLM_MODEL', 'features': feature_names, 'threshold': 0.5,
                  'score_is_calibrated': True, 'params': PARAMS, 'training_rows': len(trainable),
                  'training_apps': sorted({rows[i]['app'] for i in trainable}), **provenance})
    (folder / 'model.json').write_text(json.dumps(model), encoding='utf-8')
    (folder / 'report.json').write_text(json.dumps({'model': name, **provenance, 'leave_one_app_out': report}, indent=2),
                                        encoding='utf-8')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--rows', required=True)
    parser.add_argument('--predictions', default=str(HERE / 'out' / 'llm'))
    parser.add_argument('--llm', default='all', help='opus, gpt, gemini or all')
    parser.add_argument('--out', default=str(HERE / 'out' / 'models'))
    parser.add_argument('--config', default=str(HERE / 'models.json'))
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    rows = load_rows(args.rows)
    base = [base_features(as_finding(r)) for r in rows]
    data_sha = hashlib.sha256(Path(args.rows).read_bytes()).hexdigest()
    summary = {'baseline': build('baseline', rows, base, BASE_FEATURES, {'llm': None, 'rows_sha256': data_sha}, args.out)}
    keys = list(config['llms']) if args.llm == 'all' else [args.llm]
    for key in keys:
        predictions = load_predictions(Path(args.predictions) / key)
        manifest_path = Path(args.predictions) / key / 'manifest.json'
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        X = [b + llm_vector(predictions.get(r['record_id'])) for b, r in zip(base, rows)]
        provenance = {'llm': key, 'llm_model': config['llms'][key]['model'], 'llm_effort': config['llms'][key]['effort'],
                      'llm_actual_models': manifest.get('actual_models'), 'prompt_sha256': manifest.get('prompt_sha256'),
                      'llm_outcomes': manifest.get('outcomes'), 'rows_sha256': data_sha}
        summary[key] = build(key, rows, X, BASE_FEATURES + LLM_FEATURES, provenance, args.out)
    print(json.dumps({k: {app: v.get('overall', v) for app, v in r.items()} for k, r in summary.items()}, indent=2))


if __name__ == '__main__':
    main()
