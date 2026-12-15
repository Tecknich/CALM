# Final evaluation of the shipped CALM trees, 2026-12-11 (NodeGoat labels updated 2026-12-12)

**Answer:** the Claude Opus 5.5 tree is the only one that held up on both apps it never saw. On NodeGoat it ranked every real alert above every false one (AUROC 1.00) and put all 19 real alerts in the high band, but only 5 of the 20 false ones in the low band: the 15 alerts where ZAP names the wrong flaw on an input with a different real flaw score 0.69 to 0.70, and 12 of them land in the high band. On Juice Shop it put all 67 false alerts in the low band along with 2 of the 6 real ones (the cookie alerts). The GPT-6.2 Astra tree removes little (15 of 87 false alerts across the two apps). The Gemini 3.8 Flash tree is unstable: fine on Juice Shop, but it put 9 of 19 real NodeGoat alerts in the low band. The GPT and Gemini trees fall to AUROC 0.55 on NodeGoat. No tree is calibrated on a new app (ECE under 0.05 only on the WAVSEP fold), so read the score as a band, not a probability.

Tables: `tables.md`. Numbers: `report.json`. Per-row scores: `scores.jsonl`. Charts: `reliability.png`, `miss_rate.png`.

## What was run

- `research/calm_research/final_eval.py` (command in its docstring).
- Leave-one-app-out: the shipped recipe refitted without each of Benchmark, bWAPP, DVWA, Mutillidae and WAVSEP. The shipped files saw all eight apps, so they cannot be used here.
- Held-out apps: the shipped files in `app/engine/calm_trees/`, scored with `app/engine/calm_score.py`, on Juice Shop (73 labeled alerts) and NodeGoat (39 labeled alerts: 19 real, 20 false, scan kit and labels in `scans/nodegoat/`).
- Baselines on the same rows: raw LLM verdict, ZAP alone (pipeline's no-LLM tree) and the frozen 528-row fallback (`app/engine/calm_fallback`, trained on Benchmark, so not held out there).
- Check: the shipped files reproduce the all-apps refit exactly, and the engine's own feature code gives the same score as the research features on every row (max difference 0.0).

## Findings

- Outside bWAPP, no tree put a real alert in the low band on any leave-one-app-out fold (0 of 1,403).
- All 30 real bWAPP alerts in the Opus tree's low band are on two stored-entry pages (`sqli_7.php`, `xss_stored_1.php`), on inputs such as request headers that are not echoed; the payload on the page was stored by an earlier request. These labels look wrong. 48 bWAPP XSS rows on a request header are labeled TP in v5.
- The low band is small on the training apps (about 12% of false alerts pooled). On Benchmark and DVWA most false alerts stay in the high band.
- The tree does not rank better than the raw Opus verdict (0.90 against 0.91 pooled). It adds a usable cut: 31% of false alerts removed with 95% of real ones kept, against 17%.
- The 528-row fallback outranks every LLM tree on DVWA and the Opus tree on bWAPP and Mutillidae, and loses on WAVSEP and Juice Shop. On NodeGoat it ranks at 0.67, below the Opus tree (1.00) and above the GPT and Gemini trees (0.55).
- All three LLMs answer UNCERTAIN on the 15 NodeGoat wrong-flaw alerts, and the trees turn that into about 0.70. The raw Opus verdict leaves them at 0.5. How the tree treats UNCERTAIN is its main weakness (it is also what puts the Juice Shop cookie alerts at 0.22).

## Label rulings

- John, 2026-12-12: the label judges what ZAP reports. An alert that names the wrong flaw on an input with a different real flaw is false. This makes the 12 NodeGoat DOM XSS alerts and the 3 SQL injection alerts on `eval()` inputs false (`scans/nodegoat/label_nodegoat.py`).

## Open

- bWAPP stored-page labels: John is hand-labeling them. `research/calm_research/bwapp_stored_check.py` groups the 99 XSS rows on the three stored pages into 62 groups (`bwapp-stored-check.json`, `bwapp-stored-check-rows.csv`). In all 99 the payload appears only inside the stored-entries table; in 87 the tested input is one the page does not show. A relabel means a retrain.
- 2 NodeGoat memo alerts stay UNLABELED.
- NodeGoat has 20 false alerts in four patterns and Juice Shop 6 real ones; labels were set by one reviewer. The live add-on path was not tested.
