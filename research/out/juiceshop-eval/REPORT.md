# Juice Shop held-out test, 2026-12-09

**Answer:** with Claude Opus 5.5 as the LLM, the classifier transfers to an app it never saw: it removes 94 to 100% of Juice Shop's false positives while keeping all 6 real alerts. With GPT-6.2 Astra or Gemini 3.8 Flash it removes only about 20%, no better than the ZAP-only baseline. The test set is small (6 TP, 67 FP), so treat the ranking of models as indicative, not settled.

## Setup

- **Scan:** ZAP 2.17.1 against Juice Shop 20.5.0 on X1E, same strength and threshold as the training scans, only the rules whose alerts the model handles, 1 thread with an 8 ms delay. The target stayed up for the whole run (647 of 647 health checks). 149 alerts. Run notes: `scans/juiceshop-rescan/results/RUN-NOTES.md`.
- **Labels:** set by hand from each alert's captured response, before any LLM answer was looked at. Script with the evidence checks: `scans/juiceshop-rescan/label_juiceshop.py`.
- **Training:** all 2,092 v5 rows from the eight other apps. Juice Shop is in no training or calibration data.
- **Scoring:** `research/calm_research/external_eval.py`. Numbers: `report.json`, per-row scores: `scores.jsonl`.

| Alerts | Label | Pattern | Why |
| --- | --- | --- | --- |
| 52 SQL injection | FP | unexpected-path-500 | Quote added to a URL path segment (`/rest'/...`); the 500 is the router's "Unexpected path" error, no SQL runs |
| 13 XSS in JSON | FP | xss-non-html-nosniff | Echoed in JSON sent with nosniff (same rule as training) |
| 2 path traversal | FP | path-own-name | Payload is the resource's own name |
| 2 SQL injection | TP | known-sqli-search, known-sqli-login | Known challenges; responses show SQLite errors |
| 2 redirect | TP | known-open-redirect | Known allowlist bypass; 302 to ZAP's external host |
| 2 cookie | TP | cookie-flag-verified | Session token cookie lacks HttpOnly |
| 10 XSS | unlabeled | | 9 stored values returned in JSON (front-end rendering not verifiable), 1 `javascript:` URL in an image source and CSP header |
| 66 other | unlabeled | | Header and information alerts, outside the model's classes |

## Results (73 rows: 6 TP, 67 FP, 50 pages)

AUROC with a 95% bootstrap interval over pages. "Pattern AUROC" counts each of the 7 labeling patterns once, because 52 of the FPs are one repeated pattern. "FPs removed" is at the threshold that keeps all 6 TPs (95% retention of 6 means all 6). ECE is 10-bin, before and after recalibrating on about 50 Juice Shop alerts (median of 300 draws, measured on the remaining 23 or so).

| LLM | Model | AUROC [95%] | Pattern AUROC | FPs removed | ECE before | ECE after 50 |
| --- | --- | --- | --- | --- | --- | --- |
| none | ZAP baseline tree | 0.74 [0.19–1.00] | 0.76 | 18% | 0.44 | 0.11 |
| Claude Opus 5.5 | raw LLM verdict | 1.00 [0.99–1.00] | 0.97 | 99% | 0.14 | 0.04 |
| | constrained tree | 0.98 [0.93–1.00] | 0.99 | 94% | 0.11 | 0.05 |
| | old tree | 1.00 [1.00–1.00] | 1.00 | 100% | 0.06 | 0.01 |
| GPT-6.2 Astra | raw LLM verdict | 0.73 [0.57–1.00] | 0.79 | 19% | 0.34 | 0.06 |
| | constrained tree | 0.67 [0.27–1.00] | 0.79 | 21% | 0.46 | 0.12 |
| | old tree | 0.74 [0.27–1.00] | 0.76 | 16% | 0.23 | 0.08 |
| Gemini 3.8 Flash | raw LLM verdict | 0.73 [0.57–1.00] | 0.79 | 19% | 0.35 | 0.06 |
| | constrained tree | 0.92 [0.65–1.00] | 0.83 | 21% | 0.16 | 0.08 |
| | old tree | 0.86 [0.65–1.00] | 0.88 | 27% | 0.35 | 0.09 |

## What drives the gap

The 52 path-quote alerts decide everything. Claude called all 52 FALSE_POSITIVE. GPT and Gemini answered UNCERTAIN on all 52, so their scores for those rows tie with the real alerts they were also unsure about, and no tree on top can separate them. All three LLMs called the 13 JSON XSS alerts FP and the search SQL injection TP.

All three LLMs were UNCERTAIN on both cookie alerts, and Claude was UNCERTAIN on the passive redirect alert. Those are the TPs that sit lowest.

## Constrained tree versus old tree

On Juice Shop the old tree did at least as well as the constrained one for Claude, the reverse of the v5 leave-one-app-out finding. The cause is narrow: the constrained tree scores the two cookie TPs at 0.22, among the path-quote FPs (0.16 to 0.23), because it has little besides the LLM's UNCERTAIN to go on. The old tree uses more ZAP features and scores them at 0.91 and 0.96. With 2 rows behind that difference, it is not evidence that the old tree is better in general.

## Bands (low below 0.3, medium 0.3 to 0.7, high above 0.7; cut points untested before this)

Before any Juice Shop recalibration, rows per band and the share that are real:

| Model | Low | Medium | High |
| --- | --- | --- | --- |
| Claude, constrained | 69 rows, 3% real (the 2 cookie TPs) | none | 4 rows, 100% |
| Claude, old tree | 67 rows, 0% | 1 row, 100% | 5 rows, 100% |
| Claude, raw verdict | 66 rows, 0% | 4 rows, 75% | 3 rows, 100% |
| GPT, constrained | 16 rows, 13% | 54 rows, 2% | 3 rows, 100% |
| Gemini, constrained | 67 rows, 1% | 3 rows, 100% | 3 rows, 67% |
| ZAP baseline | 19 rows, 5% | 44 rows, 2% | 10 rows, 40% |

For Claude the bands hold in the useful sense: high is all real, and low is almost all false. The two cookie alerts in the constrained model's low band are the one miss. For GPT the medium band is where the 52 path-quote FPs pile up, so it holds no information.

## Calibration

ECE under 0.05 was reached after recalibrating on 50 alerts only for the Claude models (0.01 to 0.05). With about 23 alerts left to measure on, each ECE figure is rough: the 2.5 to 97.5% range for the Claude constrained tree is 0.03 to 0.09.

## Limits

- 6 real alerts from 4 patterns. One relabeled alert moves any number here.
- 52 of 67 FPs are one pattern. The pattern-weighted AUROC is the fairer single number.
- Labels were set by one reviewer (Claude) from captured responses, with no answer key. They were committed before the LLM answers existed, except GPT's, which I had not opened.
- ZAP found only the two best-known injection flaws in Juice Shop. Its harder ones (NoSQL, XXE, DOM XSS) raised no alerts, so they are not tested here.
- Juice Shop needed a throttled scan (it runs out of memory above about 200 requests a second), so this scan's settings differ from the training scans in speed and in the rule list.
