"""Score CALM's no-LLM fallback (app/engine/calm_fallback) with the engine's own code, against the two older
no-LLM models, on every labeled app.

  python3 -I research/calm_research/eval_fallback.py --rows scans/2026-12-08/labeled.jsonl \
      --heldout pipeline/out/checkpoint-v5/heldout.jsonl --extra scans/juiceshop-rescan/labeled-juiceshop.jsonl \
      --juiceshop-scores research/out/juiceshop-eval/scores.jsonl --out research/out/fallback-eval

Compared, AUROC per app (stdlib only, no pip):
  fallback     the frozen 528-row ExtraTrees model, exactly as the engine scores it
  prototype    the add-on's previous local classifier (prototype/data/model.json, Benchmark-only)
  zap_tree     pipeline's ZAP-only tree, leave-one-app-out scores from the checkpoint (Juice Shop: its eval scores)
The fallback trained on OWASP Benchmark cases, so its Benchmark numbers are not a held-out result.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'app' / 'engine'))
sys.path.insert(0, str(ROOT / 'app' / 'engine' / 'prototype'))
sys.path.insert(0, str(ROOT / 'pipeline'))
import calm_fallback  # noqa: E402
from phase2 import predict  # noqa: E402
from prototype_core import features  # noqa: E402
from train_per_llm import as_finding  # noqa: E402


def auroc(scores, labels):
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return round(wins / len(pos) / len(neg), 3)


def load(path):
    with open(path, encoding='utf-8') as h:
        return [json.loads(l) for l in h if l.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True)
    ap.add_argument('--heldout', required=True)
    ap.add_argument('--extra', action='append', default=[], help='more labeled rows, e.g. Juice Shop (evaluation only)')
    ap.add_argument('--juiceshop-scores', help='research/out/juiceshop-eval/scores.jsonl, for the ZAP-only tree there')
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    fb = calm_fallback.load()
    proto = json.loads((ROOT / 'app' / 'engine' / 'prototype' / 'data' / 'model.json').read_text(encoding='utf-8'))
    zap = {h['record_id']: h['baseline'] for h in load(a.heldout)}
    if a.juiceshop_scores:
        zap.update({h['record_id']: h['zap_baseline'] for h in load(a.juiceshop_scores)})
    rows = [r for p in [a.rows] + a.extra for r in load(p) if r.get('label') in ('TP', 'FP')]
    out_rows, by_app = [], {}
    for r in rows:
        f = as_finding(r)
        res = calm_fallback.classify(fb, f)
        rec = {'record_id': r['record_id'], 'app': r['app'], 'label': r['label'], 'label_source': r.get('label_source'),
               'fallback': res['calm_score'].get('p_true_positive'), 'fallback_band': res['calm_score'].get('band'),
               'prototype': predict(proto, features(f))['score_tp'], 'zap_tree': zap.get(r['record_id'])}
        out_rows.append(rec)
        by_app.setdefault(r['app'], []).append(rec)
    report = {}
    for app, rs in sorted(by_app.items()):
        entry = {'n': len(rs), 'n_fp': sum(r['label'] == 'FP' for r in rs), 'unscored': sum(r['fallback'] is None for r in rs)}
        for m in ('fallback', 'prototype', 'zap_tree'):
            sel = [r for r in rs if r[m] is not None and r['fallback'] is not None]
            entry[m] = auroc([r[m] for r in sel], [r['label'] == 'TP' for r in sel]) if sel else None
        bands = {}
        for r in rs:
            k = '%s/%s' % (r['fallback_band'] or 'none', r['label'])
            bands[k] = bands.get(k, 0) + 1
        entry['fallback_bands'] = dict(sorted(bands.items()))
        report[app] = entry
    Path(a.out).mkdir(parents=True, exist_ok=True)
    with open(Path(a.out) / 'scores.jsonl', 'w', encoding='utf-8') as h:
        for rec in out_rows:
            h.write(json.dumps(rec) + '\n')
    (Path(a.out) / 'report.json').write_text(json.dumps({'fallback': calm_fallback.describe(fb), 'apps': report}, indent=1), encoding='utf-8')
    print('%-12s %5s %5s  %8s %9s %8s' % ('app', 'n', 'FP', 'fallback', 'prototype', 'zap_tree'))
    for app, e in report.items():
        print('%-12s %5d %5d  %8s %9s %8s' % (app, e['n'], e['n_fp'], e['fallback'], e['prototype'], e['zap_tree']))


if __name__ == '__main__':
    main()
