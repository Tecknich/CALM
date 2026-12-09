# No-LLM fallback: the 528-row model

CALM uses this model when no LLM is involved: the `/classify` route (Local Analysis). `/hybrid` uses it only for an LLM without a CALM tree, as the second vote in the original agreement rule. With a tree, the hybrid verdict follows the tree's CALM score. It replaces the prototype classifier (`prototype/data/model.json`), which is still in the package, unchanged. To go back to it, set `"no_llm_model": "prototype"` in `engine.json`.

## What it is

A teammate's research model, used frozen:
- ExtraTrees, 200 trees of depth 5.
- 38 standard-library features of the captured exchange, such as:
  - status and MIME type
  - whether the payload is reflected raw or escaped, and its HTML context
  - SQL error strings, `uid=`/`passwd` output and rejection text
  - redirect target host
- Trained on 528 rows: 428 OWASP Benchmark cases, only 17 of them negatives, plus 100 synthetic BRAHMASTRA Suite A cases.

Files:
- **Byte-identical to the teammate's export:** `features_v2.py`, `predict_candidate.py` and `model.json`, from `CALM-Local-Model-528-Installer-v2.1/payload/`.
- **Pinned hashes:** `fallback.json` holds their SHA-256, and loading refuses any change.
- **Not used:** the teammate's installer, bridge patch and UI companion.
- **CALM's own code:** `__init__.py`, which handles bands, calibration and the result shape.

## Output

- **CALM score:** low, medium or high, using the same cut points as the per-LLM trees (0.3 and 0.7). It's marked experimental.
- **Verdict:** low gives FALSE_POSITIVE, medium gives UNCERTAIN, high gives TRUE_POSITIVE. The evidence gate still applies, so alerts with missing comparison controls stay UNCERTAIN.
- **Not scored:** an alert without a captured request and response gets no score.

## Why this model

AUROC on apps that neither model trained on (`research/calm_research/eval_fallback.py`):

| app | this model | prototype it replaces | pipeline ZAP-only tree |
|---|---|---|---|
| Juice Shop | 0.71 | 0.43 | 0.74 |
| WAVSEP | 0.77 | 0.74 | 0.45 |
| DVWA | 0.93 | 0.96 | 0.51 |
| bWAPP | 0.94 | 0.96 | 0.91 |
| Mutillidae | 0.98 | 0.99 | 0.92 |

- **Against the prototype:** it's level on the CALM training apps, and well ahead on Juice Shop, the one app that neither model nor CALM's own pipeline ever saw.
- **Benchmark:** no number is reported, because both models trained on Benchmark cases.

## Limits

- **Only frozen.** Retraining its 38 features on CALM's labeled apps, leaving one app out each time, lost the gains: Benchmark scored 0.37 to 0.70 and DVWA 0.63.
- **Not calibrated.** No pooled calibrator beat the raw score on held-out apps, so `fallback.json` uses `identity`. Treat the percentages as a ranking only, and refit a calibrator on a labeled sample from an app before trusting them there.
- **It does not replace the LLM path.** Used as an input to the constrained Claude tree, it lowered WAVSEP AUROC from 0.90 to 0.80, and FPs removed at 95% of TPs kept from 62% to 22%.
