"""No-LLM fallback for CALM: a teammate's frozen 528-row ExtraTrees model, scored with the standard library only.

features_v2.py, predict_candidate.py and model.json are byte-identical to the teammate's research export
(CALM-Local-Model-528-Installer-v2.1, payload/); fallback.json pins their SHA-256 and holds the bands and the
calibration. The model is used frozen: retraining its 38 features on CALM's own labeled apps lost its advantage
(see README.md). It replaces the prototype's local classifier (prototype/data/model.json, unchanged) for /classify
and the classifier half of /hybrid; set "no_llm_model": "prototype" in engine.json to go back.
Advisory only, like every CALM result: it never changes or suppresses a ZAP alert.
"""
import bisect
import hashlib
import json
import math
from pathlib import Path

from .features_v2 import extract
from .predict_candidate import score as tree_score, validate

HERE = Path(__file__).resolve().parent
PINNED = ('features_v2.py', 'predict_candidate.py', 'model.json')
VERDICT = {'low': 'FALSE_POSITIVE', 'medium': 'UNCERTAIN', 'high': 'TRUE_POSITIVE'}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(directory=HERE):
    """The fallback model plus its settings. Refuses to load if any pinned file differs from the reviewed bytes."""
    directory = Path(directory)
    meta = json.loads((directory / 'fallback.json').read_text(encoding='utf-8'))
    if meta.get('format') != 'calm-no-llm-fallback/1':
        raise ValueError('Unsupported CALM fallback format')
    for name in PINNED:
        if sha256(directory / name) != meta['sha256'][name]:
            raise ValueError('CALM fallback file changed since review: ' + name)
    model = json.loads((directory / 'model.json').read_text(encoding='utf-8'))
    validate(model)
    return {**meta, 'model': model}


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


def band(fb, p):
    b = fb['bands']
    return 'low' if p < b['low_below'] else 'high' if p > b['high_above'] else 'medium'


def describe(fb):
    return {'llm': None, 'model': fb['model_name'], 'display_name': fb['display_name'], 'experimental': fb['experimental'],
            'note': fb['note'], 'bands': fb['bands'], 'model_sha256': fb['sha256']['model.json']}


def raw_probability(fb, finding):
    """The frozen model's own score, P(TP) before calibration, or None when the exchange is incomplete."""
    trigger = finding.get('trigger') or {}
    values = extract({'attack': finding.get('attack') or '', 'evidence': finding.get('evidence') or '', 'trigger': {
        k: trigger.get(k) or '' for k in ('requestHeader', 'requestBody', 'responseHeader', 'responseBody')}})
    if not trigger.get('requestHeader') or values['missing_response']:
        return None
    return tree_score(fb['model'], [values[n] for n in fb['model']['feature_names']])


def classify(fb, finding):
    """Result for one normalized finding (prototype_core.normalize), shaped like phase2.predict plus a calm_score."""
    out = describe(fb)
    try:
        raw = raw_probability(fb, finding)
    except ValueError as e:
        raw, reason = None, 'The captured exchange could not be read: ' + str(e)
    else:
        reason = 'The fallback needs the captured request and response.'
    if raw is None:
        return {'verdict': 'UNCERTAIN', 'score_tp': None, 'score_is_calibrated': False, 'status': 'NO_LLM_FALLBACK_NOT_SCORED',
                'calm_score': {**out, 'status': 'insufficient_evidence', 'reason': reason}}
    p = calibrate(fb['calibration'], raw)
    b = band(fb, p)
    return {'verdict': VERDICT[b], 'score_tp': round(raw, 6), 'score_is_calibrated': fb['calibration']['method'] != 'identity',
            'status': 'NO_LLM_FALLBACK_ADVISORY',
            'calm_score': {**out, 'status': 'scored', 'p_true_positive': round(p, 4), 'band': b,
                           'meaning': 'low = likely false positive, high = likely real; no LLM involved, advisory only'}}
