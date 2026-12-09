"""Feature sets for the research models. Rows are calm-label/1 (see the dataset pipeline spec).

base14   exactly the 14 prototype features (prototype_core.features), so results compare with pipeline/'s baseline
noclass  zapmeta minus rule id and class flags (shortcut check)
zapmeta  base14 plus what ZAP itself says about the alert: rule, CWE class, risk, confidence, input location.
         Never URL path, parameter name, host, app or label fields (spec: features excluded).
"""
import re
import sys
from pathlib import Path

CALM = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(CALM / 'app' / 'engine' / 'prototype'))
sys.path.insert(0, str(CALM / 'pipeline'))
from prototype_core import FEATURES as BASE_FEATURES, features as base_features  # noqa: E402
from train_per_llm import as_finding  # noqa: E402

CLASSES = ['sqli', 'xss', 'pathtraver', 'rfi', 'cmdi', 'xpathi', 'ldapi', 'redirect', 'securecookie', 'none']
RISK = {'Informational': 0, 'Low': 1, 'Medium': 2, 'High': 3}
CONF = {'False Positive': 0, 'Low': 1, 'Medium': 2, 'High': 3, 'Confirmed': 4}
CWE_CLASS = {'89': 'sqli', '79': 'xss', '80': 'xss', '22': 'pathtraver', '98': 'rfi', '78': 'cmdi', '643': 'xpathi',
             '90': 'ldapi', '601': 'redirect', '614': 'securecookie'}
ALIAS = {'path': 'pathtraver', 'cookie': 'securecookie'}  # dataset pipeline's class names
META_FEATURES = (['plugin_id', 'risk_code', 'confidence_code', 'param_present', 'param_in_cookie', 'param_in_header',
                  'attack_is_timing', 'other_length', 'response_status']
                 + ['class_' + c for c in CLASSES])
CATEGORICAL = ['plugin_id']


def code(value, names):
    """ZAP risk/confidence as its numeric code. Labeled rows carry the code as a string ('3'), ZAP's API as an int
    and ZAP reports as a name ('High'); all three map to the same number. Unknown -> -1."""
    if value in names:
        return names[value]
    text = str(value).strip() if value is not None else ''
    if text.isdigit() and int(text) <= max(names.values()):
        return int(text)
    return -1


def _status(row):
    m = re.match(r'HTTP/\S+\s+(\d{3})', row.get('response_header', '') or '')
    return int(m.group(1)) if m else 0


def meta(row):
    param = row.get('param', '') or ''
    req = row.get('request_header', '') or ''
    cookie = next((l for l in req.splitlines() if l.lower().startswith('cookie:')), '')
    header_names = {l.split(':', 1)[0].strip().lower() for l in req.splitlines()[1:] if ':' in l}
    rule = str(row.get('rule_id', row.get('plugin_id', '')) or '')
    plugin = int(rule) if rule.lstrip('-').isdigit() else -1
    cls = ALIAS.get(row.get('cwe_class'), row.get('cwe_class'))
    cls = cls if cls in CLASSES else CWE_CLASS.get(str(row.get('cwe', '')), 'none')
    return ([plugin, code(row.get('risk'), RISK), code(row.get('confidence'), CONF), int(bool(param)),
             int(bool(param) and (param + '=') in cookie), int(bool(param) and param.lower() in header_names),
             int(bool(re.search(r'sleep|waitfor|benchmark\(|pg_sleep', row.get('attack', '') or '', re.I))),
             len(row.get('other_info', row.get('other', '')) or ''), _status(row)]
            + [int(cls == c) for c in CLASSES])


def build(rows, feature_set):
    base = [base_features(as_finding(r)) for r in rows]
    if feature_set == 'base14':
        return base, list(BASE_FEATURES)
    if feature_set == 'zapmeta':
        return [b + meta(r) for b, r in zip(base, rows)], list(BASE_FEATURES) + META_FEATURES
    if feature_set == 'noclass':
        # zapmeta without anything that names the bug class, to test whether the model only learns class priors
        full = [b + meta(r) for b, r in zip(base, rows)]
        names = list(BASE_FEATURES) + META_FEATURES
        keep = [i for i, n in enumerate(names) if not (n.startswith('class_') or n == 'plugin_id')]
        return [[x[i] for i in keep] for x in full], [names[i] for i in keep]
    raise ValueError(feature_set)
