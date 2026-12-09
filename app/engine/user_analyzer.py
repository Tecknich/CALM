"""Claude LLM mode backed by John's analyzer (CALM/claude_api_test.py). Standard library only.

The analyzer needs the anthropic SDK, so it runs through calm_adapter.py with
that project's own .venv interpreter. Enabled by "claude_analyzer_dir" in
engine.json; when unset, the built-in Claude path in providers.py is used.
"""
import json, os, subprocess, threading, urllib.parse
from pathlib import Path
from providers import ProviderError, credential
import keystore
from live_triage import redact

RISK = ['Informational', 'Low', 'Medium', 'High']
CONFIDENCE = ['False Positive', 'Low', 'Medium', 'High', 'Confirmed']
OMITTABLE = {'title': ('alert', 'name'), 'parameter': ('param',), 'attack': ('attack',), 'evidence': ('evidence',)}
FIELDS = ('title', 'parameter', 'attack', 'evidence', 'trigger.id', 'trigger.requestHeader', 'trigger.requestBody', 'trigger.responseHeader', 'trigger.responseBody')
ANALYZE_TIMEOUT = 900
_describe = {}
_lock = threading.Lock()


def project(config):
    value = str(config.get('claude_analyzer_dir') or '').strip()
    if not value:
        return None
    root = Path(value).expanduser()
    python = root / '.venv' / 'bin' / 'python'
    if (root / 'calm_adapter.py').is_file() and python.exists():
        return root
    return None


def enabled(config):
    return project(config) is not None


def _run(config, payload, timeout):
    root = project(config)
    if root is None:
        raise ProviderError('Claude analyzer is not configured.')
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'ANTHROPIC_WORKSPACE_ID') if os.environ.get(k)}
    if keystore.get('ANTHROPIC_API_KEY'):  # environment, OS keyring or session key; the analyzer reads it from its env
        env['ANTHROPIC_API_KEY'] = keystore.get('ANTHROPIC_API_KEY')
    try:
        done = subprocess.run([str(root / '.venv' / 'bin' / 'python'), '-I', '-B', str(root / 'calm_adapter.py')],
                              input=json.dumps(payload, ensure_ascii=False).encode('utf-8'), capture_output=True,
                              timeout=timeout, cwd=str(root), env=env)
    except subprocess.TimeoutExpired:
        raise ProviderError('Claude analyzer timed out; no decision recorded.') from None
    except OSError:
        raise ProviderError('Claude analyzer could not start; check CALM/.venv.') from None
    try:
        result = json.loads(done.stdout.decode('utf-8'))
    except ValueError:
        raise ProviderError('Claude analyzer returned invalid output; no decision recorded.') from None
    if not isinstance(result, dict):
        raise ProviderError('Claude analyzer returned invalid output; no decision recorded.')
    if result.get('error'):
        raise ProviderError(str(result['error'])[:300])
    return result


def describe(config):
    """Analyzer model/key status, cached per analyzer directory."""
    root = project(config)
    if root is None:
        return None
    with _lock:
        if str(root) not in _describe:
            try:
                _describe[str(root)] = _run(config, {'mode': 'describe'}, 60)
            except ProviderError as error:
                _describe[str(root)] = {'error': str(error)}
        return _describe[str(root)]


def apply_capabilities(config, available):
    """Point the Anthropic provider at the analyzer's model and key source."""
    info = describe(config)
    if not info or info.get('error'):
        return available
    anthropic = dict(available['Anthropic'])
    anthropic['model'] = info['model']
    if keystore.get('ANTHROPIC_API_KEY'):
        anthropic['credential'] = credential('Anthropic')
    elif info.get('key_available'):
        anthropic['credential'] = 'available (CALM/.env)'
    anthropic['analyzer'] = info.get('analyzer')
    available['Anthropic'] = anthropic
    return available


def health(config):
    root = project(config)
    if root is None:
        return {'enabled': False}
    info = describe(config) or {}
    return {'enabled': not info.get('error'), 'project': str(root), 'analyzer': info.get('analyzer'), 'model': info.get('model'),
            'web_fetch': any(str(t).startswith('web_fetch') for t in info.get('tools', [])), 'error': info.get('error')}


def _clean(value):
    return redact(value) if isinstance(value, str) else value


def zap_alerts(finding, policy):
    """The finding as ZAP alerts-endpoint JSON, with CALM redaction and omissions."""
    policy = {} if policy is None else policy
    if not isinstance(policy, dict) or set(policy) - {'omit'}:
        raise ValueError('Invalid outbound policy')
    omitted = policy.get('omit', [])
    if not isinstance(omitted, list) or any(v not in FIELDS for v in omitted) or len(set(omitted)) != len(omitted):
        raise ValueError('Invalid omission fields')
    raw = finding.get('raw_alert') or {}

    def label(table, value):
        try:
            return table[int(value)]
        except (TypeError, ValueError, IndexError):
            return str(value)

    alert = {
        'id': str(raw.get('id', finding.get('finding_id', ''))),
        'pluginId': str(raw.get('pluginId', '')),
        'alertRef': str(raw.get('pluginId', '')),
        'alert': raw.get('alert', ''),
        'name': raw.get('alert', ''),
        'risk': label(RISK, raw.get('risk')),
        'confidence': label(CONFIDENCE, raw.get('confidence')),
        'url': raw.get('url', ''),
        'method': raw.get('method', ''),
        'param': raw.get('param', ''),
        'attack': raw.get('attack', ''),
        'evidence': raw.get('evidence', ''),
        'other': raw.get('other', ''),
        'cweid': str(raw.get('cweid', '')),
        'messageId': str(raw.get('messageId', '')),
    }
    alert = {k: _clean(v) for k, v in alert.items()}
    modified = False
    for field in omitted:
        for key in OMITTABLE.get(field, ()):
            if alert.get(key):
                modified = True
            alert.pop(key, None)
    parts = urllib.parse.urlsplit(raw.get('url', ''))
    target = urllib.parse.urlunsplit((parts.scheme or 'http', parts.netloc, '/', '', '')) if parts.netloc else raw.get('url', '')
    return target, {'alerts': [alert]}, modified


def preview(config, finding, policy):
    target, alerts, modified = zap_alerts(finding, policy)
    result = _run(config, {'mode': 'preview', 'target_url': target, 'alerts': alerts}, 60)
    request = result.get('request')
    if not isinstance(request, dict) or not isinstance(result.get('request_sha256'), str):
        raise ProviderError('Claude analyzer preview was invalid.')
    if len(json.dumps(request, ensure_ascii=False).encode('utf-8')) > 400000:
        raise ProviderError('Analyzer request exceeds 400 KB; evidence was not truncated.')
    return request, result['request_sha256'], modified, target


def _parse_report(text):
    text = (text or '').strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1] if '\n' in text else ''
        text = text.rsplit('```', 1)[0]
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end <= start:
        raise ProviderError('Claude analyzer did not return a JSON report; no decision recorded.')
    try:
        report = json.loads(text[start:end + 1])
    except ValueError:
        raise ProviderError('Claude analyzer returned invalid JSON; no decision recorded.') from None
    if not isinstance(report, dict):
        raise ProviderError('Claude analyzer returned invalid JSON; no decision recorded.')
    return report


def _entries(report, key):
    value = report.get(key)
    return [e for e in value if isinstance(e, dict)] if isinstance(value, list) else []


def _ids(entry):
    return {str(i) for i in entry.get('alert_ids', []) if isinstance(i, (str, int))}


def to_prediction(report, alert_id):
    """Map the analyzer's batch report onto one CALM verdict for alert_id."""
    alert_id = str(alert_id)
    fp = [e for e in _entries(report, 'likely_false_positives') if alert_id in _ids(e)]
    noise = [e for e in _entries(report, 'accepted_risk_or_noise') if alert_id in _ids(e)]
    unsure = [e for e in _entries(report, 'uncertain_needs_manual_review') if alert_id in _ids(e)]
    mode = report.get('verification_mode', 'unknown')
    profile = str(report.get('site_profile', '')).strip()
    notes = str((report.get('summary') or {}).get('notes', '')).strip() if isinstance(report.get('summary'), dict) else ''
    context = ['Verification: ' + ('live site checked with web_fetch' if mode == 'live' else 'alert data only (not verified live)')]
    if profile:
        context.append('Site profile: ' + profile)
    if len(fp) + len(noise) + len(unsure) > 1:
        return {'verdict': 'UNCERTAIN', 'confidence': None,
                'explanation': 'The analyzer listed this alert in more than one category; treat as uncertain.',
                'evidence': context, 'next': 'Review the alert manually.'}
    if fp:
        e = fp[0]
        try:
            likelihood = max(0, min(100, int(e.get('false_positive_likelihood'))))
        except (TypeError, ValueError):
            likelihood = None
        evidence = context + ['Live check: ' + str(e.get('verification', 'not verified'))]
        return {'verdict': 'FALSE_POSITIVE', 'confidence': None if likelihood is None else likelihood / 100.0,
                'explanation': str(e.get('reasoning', '')).strip() or 'Analyzer marked this alert as a likely false positive.',
                'evidence': evidence, 'next': str(e.get('how_to_confirm', '')).strip() or 'Confirm manually before dismissing.'}
    if unsure:
        e = unsure[0]
        return {'verdict': 'UNCERTAIN', 'confidence': None,
                'explanation': str(e.get('reason', '')).strip() or 'Analyzer could not decide; manual review needed.',
                'evidence': context, 'next': str(e.get('reason', '')).strip() or 'Run the manual test described above.'}
    if noise:
        e = noise[0]
        return {'verdict': 'TRUE_POSITIVE', 'confidence': None,
                'explanation': 'Real but low value: ' + (str(e.get('note', '')).strip() or 'accepted risk or noise.'),
                'evidence': context, 'next': 'Decide whether to accept the risk or fix it; it is not a false positive.'}
    return {'verdict': 'TRUE_POSITIVE', 'confidence': None,
            'explanation': 'The analyzer counted this alert as likely real.' + (' ' + notes if notes else ''),
            'evidence': context, 'next': 'Fix or verify the issue; the analyzer did not consider it a false positive.'}


def analyze(config, finding, policy, approved_sha256):
    target, alerts, _ = zap_alerts(finding, policy)
    result = _run(config, {'mode': 'analyze', 'target_url': target, 'alerts': alerts, 'approved_sha256': approved_sha256}, ANALYZE_TIMEOUT)
    report = _parse_report(result.get('text'))
    prediction = to_prediction(report, alerts['alerts'][0]['id'])
    meta = {'actual_model': result.get('model'), 'web_fetches': result.get('web_fetches'), 'fallback_used': result.get('fallback_used'),
            'usage': result.get('usage'), 'analyzer_report': report}
    return prediction, meta


def connection_test(config):
    result = _run(config, {'mode': 'test'}, 120)
    if result.get('connected') is not True:
        raise ProviderError('Connection response was incomplete. Connection not verified.')
    return result.get('model')
