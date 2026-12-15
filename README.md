# CALM: Calibrated Alert Triage with Language Models

CALM is a ZAP add-on that helps an analyst decide which ZAP alerts are worth their time. For each alert it reads the captured HTTP request and response, asks a language model whether the evidence supports the reported flaw, and turns that answer into a calibrated **low / medium / high** score. CALM is advisory: it never hides, changes or suppresses a ZAP alert.

Course project for 695.723 Advanced Web Security, Johns Hopkins Whiting School of Engineering (John Bannon, Lakshmi Nagireddi).

## How it works

| Mode | What it does |
|---|---|
| **LLM** | Sends the alert and its evidence to Claude, GPT or Gemini and shows the verdict (true positive, false positive or uncertain) with the CALM score. |
| **Hybrid** | Same LLM call; the verdict follows the score band (low = false positive, medium = uncertain, high = true positive). |
| **Classifier** | No LLM and no network. A frozen local ExtraTrees model (528 training rows, 38 HTTP features) scores the alert. |

The CALM score comes from a small tree per LLM (`app/engine/calm_trees/`): LightGBM, depth 2, monotone in the LLM's signed confidence, no bug-class flags, Platt-calibrated on held-out groups. Details are in [CALM_SCORE.md](CALM_SCORE.md).

| LLM | Status |
|---|---|
| Claude Opus 5.5 (`claude-opus-5-5`) | default |
| GPT-6.2 Astra (`gpt-6.2-astra`) | experimental |
| Gemini 3.8 Flash (`gemini-3.8-flash`) | experimental |

## Results in brief

Trained on 2,092 labeled alerts from eight apps (OWASP Benchmark, WAVSEP, DVWA, bWAPP, Mutillidae II, crAPI, VAmPI, WebGoat). Tested leave-one-app-out and on two apps never used in training (Juice Shop, NodeGoat).

| Claude Opus 5.5 tree | AUROC | False positives removed, 95% of real alerts kept |
|---|---|---|
| Leave-one-app-out, five apps pooled | 0.90 | 31% |
| Juice Shop (6 real, 67 false) | 0.98 | 94% (all 6 kept) |
| NodeGoat (19 real, 5 false) | 1.00 | 100% |

- The tree ranks about as well as the raw Claude verdict (0.90 vs 0.91 pooled) but removes more false positives at the same safety level (31% vs 17%).
- GPT and Gemini transfer less reliably to new apps.
- Scores are not well calibrated on new apps (pooled ECE 0.14 to 0.20), so CALM shows bands rather than percentages.
- At the default 0.3 cut, two real Juice Shop cookie-flag alerts land in the low band. Review before dismissing anything.

Full numbers: [research/out/final-eval/](research/out/final-eval/) (`REPORT.md`, `tables.md`, `report-sources.md`).

## Install (Linux)

Requirements: Linux, ZAP 2.17+, Java 17+, Python 3.10+. No pip dependencies.

Start ZAP once, close every ZAP window, then from the repo root:

```sh
sh build.sh            # only when building from source; needs a JDK
sh install.sh --zap-closed
```

Options: `--zap-home /your/profile` for a non-default ZAP profile (find it under ZAP Help > Support Info), `--port 8877` to change the engine port. Re-run `install.sh` after pulling changes: `build.sh` alone does not update the engine.

## API keys

Add an Anthropic, OpenAI or Gemini key under **Tools > Options > CALM > API keys**. With "Remember" on, the key goes to your OS keyring; otherwise it lasts for the ZAP session. Environment variables (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`) take precedence. Without a key, use Classifier mode. CALM never writes a plaintext key to its own files.

LLM and Hybrid modes send the selected evidence to the provider and can incur charges. CALM shows the exact outbound evidence first and lets you omit fields; omitting fields removes the CALM score. See [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md) and [PRIVACY_AND_READINESS.md](PRIVACY_AND_READINESS.md).

## Using it

- **Analyze All Findings** for the current ZAP session, or right-click an alert > **Analyze in CALM**.
- **Import a Live Report** / **Open Report** for saved ZAP JSON reports. Traditional-JSON-plus reports carry request and response; plain reports have no HTTP history and stay UNCERTAIN.
- **Batch Report** shows and exports every outcome. Batches run in parallel (default 6 requests) with retries on rate limits. See [BATCH_REPORTS.md](BATCH_REPORTS.md) and [SAVED_RESULTS_AND_RESUME.md](SAVED_RESULTS_AND_RESUME.md).
- Local data lives in `${XDG_DATA_HOME:-~/.local/share}/calm/data`. Don't share it: it holds captured traffic.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | Java ZAP add-on |
| `app/engine/` | Python engine: bridge, providers, CALM score (`calm_score.py`, `calm_trees/`), no-LLM fallback (`calm_fallback/`) |
| `pipeline/` | Labeling, LLM runner and training pipeline (stdlib only) |
| `research/` | Offline training and evaluation code (pip deps allowed) and saved outputs in `research/out/` |
| `scans/` | Scan kits and labels for the held-out apps (Juice Shop, NodeGoat) |
| `tests/` | Engine unit tests |

Reproduce the final evaluation: see the command in the docstring of `research/calm_research/final_eval.py`, and `research/README.md`.

## Limitations

- Held-out test sets are small (Juice Shop has 6 real alerts, NodeGoat 5 false ones), and one reviewer set the labels.
- Some bWAPP training labels on stored-entry pages look wrong and have not been relabeled.
- Only injection-type alerts are modeled; header and informational alerts are not scored.
- The v5 training corpus itself is not in this repo; summaries are in `research/out/final-eval/report-sources.md`.

## License

GPL-3.0; see [LICENSE](LICENSE). Gradle wrapper files are Apache-2.0; see [licenses/](licenses/).
