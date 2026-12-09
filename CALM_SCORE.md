# CALM score

In LLM and Hybrid modes, CALM now puts a **low / medium / high** score next to each analyzed alert: in the findings list (`CALM high`), under the verdict in the Assessment pane, and as a column in the Batch Report.

- **low**: likely a false positive (calibrated P(real) below 0.3)
- **medium**: between 0.3 and 0.7
- **high**: likely real (above 0.7)

The score is advisory, like everything in CALM. It never changes, hides or suppresses a ZAP alert.

## How it is made

Each LLM has its own small tree (`app/engine/calm_trees/<llm>.json`). The tree takes the LLM's verdict and confidence, plus a few facts about the captured exchange (is the payload in the request and the response, is the evidence in the response, is it a timing payload), and returns a calibrated probability that the alert is real. The trees:

- are monotone in the LLM's confidence: a more confident "false positive" never raises the score
- are shallow (depth 2) and use no bug-class flags, so they don't just learn which classes tend to be real
- were calibrated last, on held-out groups of the training apps
- were trained on all eight labeled apps (OWASP Benchmark, WAVSEP, DVWA, bWAPP, Mutillidae II, crAPI, VAmPI, WebGoat; labels v5). Juice Shop was never trained on.

| LLM | Status | Juice Shop AUROC (never trained on) |
|---|---|---|
| Claude Opus 5.5 (`claude-opus-5-5`) | **default** | 0.98 |
| GPT-6.2 Astra (`gpt-6.2-astra`) | experimental (shown as `*`) | 0.67 |
| Gemini 3.8 Flash (`gemini-3.8-flash`) | experimental (shown as `*`) | 0.92 |

GPT and Gemini answer UNCERTAIN on whole alert families they haven't seen (for example all 52 Juice Shop path-quote alerts), so their scores sit in the middle band there.

## When there is no score

A tree only fits verdicts made the way its training verdicts were made. So, for a model that has a tree, the add-on sends the request exactly as the training pipeline did (same prompt, payload, redaction, effort and output limit; `app/engine/calm_llm.py`, byte-identical to `pipeline/llm_runner.py`). The original harness `app/engine/prototype/live_triage.py` is unchanged.

The score shows "none", with the reason in the result text, when:

- the model has no tree (any model other than the three above)
- you omitted evidence fields in the preview
- the Claude analyzer project (`claude_analyzer_dir`) is enabled, since it uses its own prompt
- there was no LLM answer (no captured request for the alert)

The local Classifier mode (`prototype/data/model.json`) is separate and unchanged.

## Known limits

- Calibration doesn't transfer perfectly across apps; on a new app the bands are a guide, not a guarantee. In-ZAP recalibration from your own review labels is not built yet.
- The 0.3 / 0.7 cut points are defaults, not tuned.
- On Juice Shop the Opus tree put the 2 cookie-flag true positives in the low band (every LLM answered UNCERTAIN on cookie alerts).
- The trees don't use ZAP's risk or confidence. Read correctly, ZAP confidence mostly says which rule fired (435 of 499 training false positives are "Low"), and a tree that used it overruled confident LLM "false positive" verdicts. Even a capped adjustment (1 logit per confidence level) pushed 36 real WAVSEP alerts into the low band and 352 into medium for Opus, because most real WAVSEP alerts are "Low" confidence. Details: `research/calm_research/weak_conf.py`, `research/out/weak-conf/`.

## Rebuilding the trees

```sh
pip install -r research/requirements.txt
python3 -I research/calm_research/export_trees.py --rows scans/2026-12-08/labeled.jsonl \
    --llm-dir pipeline/out/llm --out app/engine/calm_trees
python3 -I -m unittest discover -s tests
```

The export fails if the engine's scorer differs from LightGBM by more than 1e-9 on any training row. After changing files under `app/`, refresh `SHA256SUMS.json` or `install.py` refuses the package.

## No LLM

`/classify` uses the frozen 528-row model in `app/engine/calm_fallback/`. It gives the same low/medium/high CALM score, marked experimental. Its README has the evaluation. `"no_llm_model": "prototype"` in `engine.json` restores the old prototype classifier.

## Hybrid

With a CALM tree, `/hybrid` gives the tree's band as its verdict: low gives FALSE_POSITIVE, medium gives UNCERTAIN and high gives TRUE_POSITIVE. The tree already combines the LLM verdict with ZAP evidence features, so no second classifier votes. An LLM without a tree, including John's Claude analyzer, keeps the original rule. That rule gives the LLM's verdict only when the no-LLM classifier agrees and the evidence checks pass, and UNCERTAIN otherwise.
