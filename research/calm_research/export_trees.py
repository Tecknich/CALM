"""Export the per-LLM constrained trees (constrained.py, no class flags) to JSON the add-on's engine can score.

  python3 -I research/calm_research/export_trees.py --rows scans/2026-12-08/labeled.jsonl \
      --llm-dir pipeline/out/llm --out app/engine/calm_trees

Each LLM gets one file, <llm>.json, fitted exactly as external_eval.py fits its 'constrained' model: every tier A
and B labeled row, all label sources, LightGBM with llm_signed monotone, depth 2, then a calibrator fitted last on
held-out training groups (isotonic at 500+ rows, Platt below). The JSON holds the trees as flat node arrays and the
calibrator as numbers, so app/engine/calm_score.py needs only the standard library. The export is checked against
LightGBM's own predictions on every training row and fails if any score differs by more than 1e-9.
"""
import argparse
import datetime
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import constrained as C  # noqa: E402

CALM = HERE.parent.parent
CONFIG = json.loads((CALM / 'pipeline' / 'models.json').read_text(encoding='utf-8'))
MODELS = CONFIG['llms']
_prompt = (CALM / 'pipeline' / CONFIG['prompt_file']).read_text(encoding='utf-8')
assert _prompt == (CALM / 'app' / 'engine' / 'prototype' / 'prompt.txt').read_text(encoding='utf-8'), 'pipeline prompt differs from the add-on prompt'
sys.path.insert(0, str(CALM / 'pipeline'))
from llm_runner import GUARD  # noqa: E402
PROMPT_SHA = hashlib.sha256((_prompt + GUARD).encode('utf-8')).hexdigest()
EXPERIMENTAL = {'opus': False, 'gpt': True, 'gemini': True}
NOTES = {
    'opus': 'Default. The only LLM whose tree held up on Juice Shop, an app it never trained on (AUROC 0.98).',
    'gpt': 'Experimental. Answers UNCERTAIN on whole alert families it has not seen; Juice Shop AUROC 0.67.',
    'gemini': 'Experimental. Answers UNCERTAIN on whole alert families it has not seen; Juice Shop AUROC 0.92.',
}


def flatten(tree):
    """LightGBM's nested tree_structure -> flat arrays; leaves have feature -1."""
    nodes = {'feature': [], 'threshold': [], 'left': [], 'right': [], 'default_left': [], 'value': []}

    def walk(n):
        i = len(nodes['feature'])
        for k in nodes:
            nodes[k].append(None)
        if 'leaf_value' in n:
            nodes['feature'][i], nodes['threshold'][i], nodes['left'][i], nodes['right'][i] = -1, 0.0, -1, -1
            nodes['default_left'][i], nodes['value'][i] = True, float(n['leaf_value'])
            return i
        if n.get('decision_type') != '<=':
            raise ValueError('unsupported split ' + str(n.get('decision_type')))
        nodes['feature'][i], nodes['threshold'][i] = int(n['split_feature']), float(n['threshold'])
        nodes['default_left'][i], nodes['value'][i] = bool(n.get('default_left', True)), 0.0
        nodes['left'][i] = walk(n['left_child'])
        nodes['right'][i] = walk(n['right_child'])
        return i

    walk(tree['tree_structure'])
    return nodes


def calibrator_spec(scores, y):
    """Same rule as constrained.calibrator, written out as numbers."""
    from sklearn.isotonic import IsotonicRegression
    from sklearn.linear_model import LogisticRegression
    if len(set(y.tolist())) < 2:
        return {'method': 'identity'}
    if len(y) >= 500:
        iso = IsotonicRegression(out_of_bounds='clip', y_min=0, y_max=1).fit(scores, y)
        return {'method': 'isotonic', 'x': [float(v) for v in iso.X_thresholds_], 'y': [float(v) for v in iso.y_thresholds_]}
    z = np.log(np.clip(scores, 1e-6, 1 - 1e-6) / np.clip(1 - scores, 1e-6, 1)).reshape(-1, 1)
    lr = LogisticRegression(C=1e6).fit(z, y)
    return {'method': 'platt', 'a': float(lr.coef_[0][0]), 'b': float(lr.intercept_[0])}


def fit(rows, X, y, seed=7):
    """constrained.fit_constrained, keeping the booster and calibrator so they can be written out."""
    import lightgbm as lgb
    from sklearn.model_selection import GroupShuffleSplit
    groups = np.array([r['group_id'] for r in rows])
    fit_i, cal_i = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed).split(X, y, groups))
    C.validate_groups(groups[fit_i].tolist(), groups[cal_i].tolist())
    m = lgb.LGBMClassifier(monotone_constraints=[C.MONOTONE.get(n, 0) for n in C.CURATED], **C.LGB)
    m.fit(X[fit_i], y[fit_i], sample_weight=np.array(C.pipeline_weights([rows[i] for i in fit_i])))
    cal = calibrator_spec(m.predict_proba(X[cal_i])[:, 1], y[cal_i])
    return m, cal, len(fit_i), len(cal_i)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--llm-dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--bands', default='0.3,0.7')
    a = ap.parse_args(argv)
    import lightgbm
    sys.path.insert(0, str(CALM / 'app' / 'engine'))
    import calm_score  # the engine's own scorer: the export must round-trip through it

    C.CURATED[:] = [c for c in C.CURATED if not c.startswith('class_')]
    rows = [r for r in C.load_jsonl(a.rows) if r.get('label') in ('TP', 'FP') and r.get('label_tier') in ('A', 'B')]
    y = np.array([int(r['label'] == 'TP') for r in rows])
    lo, hi = [float(v) for v in a.bands.split(',')]
    rows_sha = hashlib.sha256(Path(a.rows).read_bytes()).hexdigest()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for llm in C.LLMS:
        preds = {p['record_id']: p for p in C.load_jsonl(Path(a.llm_dir) / llm / 'predictions.jsonl')}
        X = C.curated_matrix(rows, preds)
        m, cal, n_fit, n_cal = fit(rows, X, y)
        ref_fn, _ = C.fit_constrained(rows, X, y)
        ref = ref_fn(X)
        dump = m.booster_.dump_model()
        assert dump['objective'].startswith('binary'), dump['objective']
        assert dump['feature_names'] == ['Column_%d' % i for i in range(len(C.CURATED))] or dump['feature_names'] == C.CURATED
        const = [n for i, n in enumerate(C.CURATED) if len(set(X[:, i].tolist())) == 1]
        info = MODELS[llm]
        model = {
            'format': 'calm-constrained-tree/1',
            'llm': llm, 'model': info['model'], 'display_name': info['display_name'], 'provider': info['provider'],
            'experimental': EXPERIMENTAL[llm], 'note': NOTES[llm],
            'features': list(C.CURATED), 'monotone': dict(C.MONOTONE),
            'constant_in_training': const,
            'trees': [flatten(t) for t in dump['tree_info']],
            'calibration': cal,
            'bands': {'low_below': lo, 'high_above': hi,
                      'note': 'Cut points on calibrated P(TP). Not tuned: 0.3/0.7 are the defaults the Juice Shop test reported.'},
            # How the add-on must call the model so its verdicts look like the ones the tree learned from
            # (pipeline/llm_runner.build_request with these settings). app/engine/calm_llm.py reads this.
            'request': {k: v for k, v in {
                'provider': info['provider'], 'model': info['model'], 'effort': info.get('effort'),
                'api_version': info.get('api_version'), 'structured_output_style': info.get('structured_output_style'),
                'max_output_tokens': CONFIG['max_output_tokens'], 'max_request_bytes': CONFIG['max_request_bytes'],
                'key_env': {'anthropic': 'ANTHROPIC_API_KEY', 'openai': 'OPENAI_API_KEY', 'gemini': 'GEMINI_API_KEY'}[info['provider']],
            }.items() if v is not None},
            'output': 'P(alert is a true positive), calibrated on held-out groups of the training apps',
            'training': {'rows': len(rows), 'fit_rows': n_fit, 'calibration_rows': n_cal,
                         'apps': sorted({r['app'] for r in rows}), 'label_tiers': ['A', 'B'], 'label_sources': 'all',
                         'labels': 'calm-label/1 v5', 'labels_sha256': rows_sha, 'prompt': 'app/engine/prototype/prompt.txt',
                         'system_prompt_sha256': PROMPT_SHA,
                         'effort': info.get('effort'), 'lightgbm': lightgbm.__version__, 'lgb_params': C.LGB,
                         'exported_utc': datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()},
        }
        got = []
        for r, x in zip(rows, X):
            vec = calm_score.vector(model, dict(zip(C.CURATED, x.tolist())))
            got.append(calm_score.probability(model, vec))
        diff = float(np.max(np.abs(np.array(got) - ref)))
        if not diff <= 1e-9:
            raise SystemExit('%s: exported tree differs from LightGBM by %g' % (llm, diff))
        model['training']['max_abs_diff_vs_lightgbm'] = diff
        path = Path(a.out) / (llm + '.json')
        path.write_text(json.dumps(model, indent=1) + '\n', encoding='utf-8')
        print('%s: %d trees, calibration %s, constant features %s, max diff %.1e -> %s'
              % (llm, len(model['trees']), cal['method'], const, diff, path))


if __name__ == '__main__':
    main()
