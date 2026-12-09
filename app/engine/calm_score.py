"""CALM score: one constrained tree per LLM, scored with the standard library only (Python 3.10+, no pip).

The trees come from research/calm_research/export_trees.py. Each turns one LLM verdict on one ZAP alert, plus a
few facts about the captured exchange, into a calibrated P(alert is a true positive), shown as low / medium / high.
A tree is only used for the exact model it was trained on, and only on a real answer from that model to the
unchanged prompt (app/engine/prototype/prompt.txt). Everything else gets a status that says why there is no score.
The score is advisory, like every CALM result: it never changes or suppresses a ZAP alert.
"""
import bisect
import json
import math
import re
from pathlib import Path

from prototype_core import FEATURES as BASE_FEATURES, features as base_features

TREES_DIR = Path(__file__).resolve().parent / 'calm_trees'
DEFAULT_LLM = 'opus'
# Same mappings as research/calm_research/features.py. ZAP's API gives risk and confidence as numbers, which these
# name-keyed maps turn into -1, exactly as in training, so both features are constant there and never split on.
RISK = {'Informational': 0, 'Low': 1, 'Medium': 2, 'High': 3}
CONF = {'False Positive': 0, 'Low': 1, 'Medium': 2, 'High': 3, 'Confirmed': 4}
TIMING = re.compile(r'sleep|waitfor|benchmark\(|pg_sleep', re.I)
VERDICTS = ('TRUE_POSITIVE', 'FALSE_POSITIVE', 'UNCERTAIN')


def load(directory=TREES_DIR):
    """All exported trees, keyed by LLM ('opus', 'gpt', 'gemini'). A missing folder means no trees, not an error."""
    trees = {}
    for path in sorted(Path(directory).glob('*.json')):
        model = json.loads(path.read_text(encoding='utf-8'))
        if model.get('format') != 'calm-constrained-tree/1':
            raise ValueError('Unsupported CALM tree format in ' + path.name)
        trees[model['llm']] = model
    return trees


def for_model(trees, model_id):
    """The tree trained on this exact model. A dated snapshot of it (model_id + '-YYYYMMDD') counts as the same."""
    for tree in trees.values():
        if model_id == tree['model'] or str(model_id).startswith(tree['model'] + '-'):
            return tree
    return None


def llm_values(prediction):
    """(signed confidence, uncertain, no answer), as constrained.signed() computes them."""
    if not prediction or prediction.get('verdict') not in VERDICTS:
        return 0.0, 0, 1
    c = float(prediction.get('confidence') or 0.0)
    v = prediction['verdict']
    return (c if v == 'TRUE_POSITIVE' else -c if v == 'FALSE_POSITIVE' else 0.0), int(v == 'UNCERTAIN'), 0


def feature_values(finding, prediction):
    """Feature name -> value for one normalized finding (prototype_core.normalize) and one LLM verdict."""
    base = dict(zip(BASE_FEATURES, base_features(finding)))
    alert = finding.get('raw_alert') or {}
    signed, uncertain, no_answer = llm_values(prediction)
    values = {
        'llm_signed': signed, 'llm_uncertain': uncertain, 'llm_no_answer': no_answer,
        'confidence_code': CONF.get(alert.get('confidence'), -1), 'risk_code': RISK.get(alert.get('risk'), -1),
        'attack_is_timing': int(bool(TIMING.search(finding.get('attack') or ''))),
        # The labeler's 'quality' field: reference_consistent whenever the request was captured.
        'quality_ok': int(bool((finding.get('trigger') or {}).get('requestHeader'))),
    }
    for name in BASE_FEATURES:
        values.setdefault(name, base[name])
    return values


def vector(tree, values):
    return [float(values[name]) for name in tree['features']]


def raw_score(tree, x):
    total = 0.0
    for t in tree['trees']:
        n = 0
        while t['feature'][n] != -1:
            v = x[t['feature'][n]]
            go_left = t['default_left'][n] if math.isnan(v) else v <= t['threshold'][n]
            n = t['left'][n] if go_left else t['right'][n]
        total += t['value'][n]
    return total


def calibrate(cal, p):
    method = cal['method']
    if method == 'identity':
        return p
    if method == 'isotonic':
        xs, ys = cal['x'], cal['y']
        if p <= xs[0]:
            return ys[0]
        if p >= xs[-1]:
            return ys[-1]
        i = bisect.bisect_right(xs, p)
        x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
        return y0 if x1 == x0 else y0 + (y1 - y0) * (p - x0) / (x1 - x0)
    if method == 'platt':
        z = math.log(min(max(p, 1e-6), 1 - 1e-6) / min(max(1 - p, 1e-6), 1))
        return 1 / (1 + math.exp(-(cal['a'] * z + cal['b'])))
    raise ValueError('Unknown calibration ' + str(method))


def probability(tree, x):
    raw = raw_score(tree, x)
    return calibrate(tree['calibration'], 1 / (1 + math.exp(-max(-700.0, min(700.0, raw)))))


def band(tree, p):
    b = tree['bands']
    return 'low' if p < b['low_below'] else 'high' if p > b['high_above'] else 'medium'


def describe(tree):
    return {'llm': tree['llm'], 'model': tree['model'], 'display_name': tree['display_name'],
            'experimental': tree['experimental'], 'note': tree['note'], 'bands': tree['bands']}


def score(trees, finding, prediction, model_id, same_prompt=True):
    """CALM score for one alert. Returns a dict with status 'scored' and band, or another status and a reason."""
    tree = for_model(trees, model_id) if model_id else None
    if tree is None:
        known = ', '.join(t['display_name'] + ' (' + t['model'] + ')' for t in trees.values()) or 'none installed'
        return {'status': 'no_tree_for_model', 'model': model_id,
                'reason': 'No CALM tree was trained on this model. Trained models: ' + known + '.'}
    out = describe(tree)
    if not same_prompt:
        return {**out, 'status': 'not_comparable', 'reason': 'This verdict came from a different prompt than the tree was trained on.'}
    if not prediction or prediction.get('verdict') not in VERDICTS:
        return {**out, 'status': 'no_llm_answer', 'reason': 'No LLM verdict to score.'}
    p = probability(tree, vector(tree, feature_values(finding, prediction)))
    return {**out, 'status': 'scored', 'p_true_positive': round(p, 4), 'band': band(tree, p),
            'meaning': 'low = likely false positive, high = likely real; calibrated on the training apps, advisory only'}
