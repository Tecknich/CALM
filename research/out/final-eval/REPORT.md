# Final evaluation of the shipped CALM trees, 2026-12-11

**Answer:** the Claude Opus 5.5 tree is the only one that held up on both apps it never saw. On NodeGoat it put all 19 real alerts in the high band and all 5 false ones in the low band; on Juice Shop it put all 67 false alerts in the low band along with 2 of the 6 real ones (the cookie alerts). The GPT-6.2 Astra tree removes little (15 of 72 false alerts across the two apps). The Gemini 3.8 Flash tree is unstable: fine on Juice Shop, but it put 9 of 19 real NodeGoat alerts in the low band. No tree is calibrated on a new app (ECE under 0.05 only on the WAVSEP fold and for Opus on NodeGoat), so read the score as a band, not a probability.

Tables: `tables.md`. Numbers: `report.json`. Per-row scores: `scores.jsonl`. Charts: `reliability.png`, `miss_rate.png`.

## What was run

- `research/calm_research/final_eval.py` (command in its docstring).
- Leave-one-app-out: the shipped recipe refitted without each of Benchmark, bWAPP, DVWA, Mutillidae and WAVSEP. The shipped files saw all eight apps, so they cannot be used here.
- Held-out apps: the shipped files in `app/engine/calm_trees/`, scored with `app/engine/calm_score.py`, on Juice Shop (73 labeled alerts) and NodeGoat (24 labeled alerts, scan kit and labels in `scans/nodegoat/`).
- Baselines on the same rows: raw LLM verdict, ZAP alone (pipeline's no-LLM tree) and the frozen 528-row fallback (`app/engine/calm_fallback`, trained on Benchmark, so not held out there).
- Check: the shipped files reproduce the all-apps refit exactly, and the engine's own feature code gives the same score as the research features on every row (max difference 0.0).

## Findings

- Outside bWAPP, no tree put a real alert in the low band on any leave-one-app-out fold (0 of 1,403).
- All 30 real bWAPP alerts in the Opus tree's low band are on two stored-entry pages (`sqli_7.php`, `xss_stored_1.php`), on inputs such as request headers that are not echoed; the payload on the page was stored by an earlier request. These labels look wrong. 48 bWAPP XSS rows on a request header are labeled TP in v5.
- The low band is small on the training apps (about 12% of false alerts pooled). On Benchmark and DVWA most false alerts stay in the high band.
- The tree does not rank better than the raw Opus verdict (0.90 against 0.91 pooled). It adds a usable cut: 31% of false alerts removed with 95% of real ones kept, against 17%.
- The 528-row fallback outranks every LLM tree on DVWA and the Opus tree on bWAPP and Mutillidae, and loses on WAVSEP, Juice Shop and NodeGoat.

## Open

- bWAPP stored-page labels: hand-check, relabel, retrain.
- NodeGoat alerts left UNLABELED: 3 SQL injection alerts on inputs that are really run by `eval()`, 12 DOM XSS alerts on pages whose XSS is through form fields, 2 memo alerts. They need a rule for "ZAP names the wrong flaw on an input that has a real one".
- NodeGoat has 5 false alerts and Juice Shop 6 real ones; labels were set by one reviewer. The live add-on path was not tested.
