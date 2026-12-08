# CALM per-LLM pipeline

One LLM-feature run and one calibrated boosted-tree model per LLM, plus a baseline with no LLM features. New code only: the original harness in `app/engine/prototype/` is not changed, and a test checks its hashes against `SHA256SUMS.json`.

| LLM key | Model | Provider API | Key variable |
| --- | --- | --- | --- |
| `opus` | `claude-opus-5-5` | Anthropic Messages | `CALM_ANTHROPIC_API_KEY` |
| `gpt` | `gpt-6.2-astra` | OpenAI Responses | `OPENAI_API_KEY` |
| `gemini` | `gemini-4-neon` | Gemini generateContent | `GEMINI_API_KEY` |

Model IDs and reasoning effort (`high` for all three) live in `models.json`. Standard library only, Python 3.10+.

## Steps

```sh
cd CALM
export CALM_ANTHROPIC_API_KEY=... OPENAI_API_KEY=... GEMINI_API_KEY=...

# 1. One synthetic call per LLM: confirms key, model ID and structured-output format
python3 -I pipeline/llm_runner.py check --llm all

# 2. Optional: write every request to disk without sending, to inspect redaction
python3 -I pipeline/llm_runner.py prepare --llm opus --rows labeled.jsonl

# 3. Full run. Reruns reuse cached responses; identical alerts share one call
python3 -I pipeline/llm_runner.py run --llm all --rows labeled.jsonl

# 4. Train baseline + one model per LLM, with leave-one-app-out reports
python3 -I pipeline/train_per_llm.py --rows labeled.jsonl

# Tests (offline, no keys)
python3 -I -m unittest discover -s pipeline/tests
```

Outputs go to `pipeline/out/llm/<key>/` (predictions.jsonl, manifest.json, cached responses) and `pipeline/out/models/<name>/` (model.json, report.json). The out folder holds raw HTTP evidence and provider responses: keep it private.

## What changed from the original harness

- Three providers instead of one, each pinned in `models.json`. The prompt is a byte-for-byte copy of `prototype/prompt.txt`, plus the same guard text the original appended.
- No five-call study cap. Every call is logged, including refusals, incomplete answers and errors, so no row drops silently.
- Retries with backoff on rate limits and server errors (up to 6 attempts).
- Extra redaction on top of the original: WAVSEP false-positive folder names and the DVWA security level are hidden, because they give away the label.
- Larger request limit (400 KB instead of 40 KB). Oversized requests are recorded as `oversize`, never truncated.
- Anthropic requests use the `x-api-key` header and no thinking or temperature settings, because Claude Opus 5.5 rejects both.
- No automatic switch to a fallback model on refusal: each dataset must come from one model only. Refusals are kept as `llm_no_answer` features.

## Live check status

`check --llm all` passed for all three models on 2026-12-08. Gemini needed `"structured_output_style": "responseJsonSchema"` (the `responseFormat` field was rejected with HTTP 400). The Anthropic key is read from `CALM_ANTHROPIC_API_KEY`, because cloud sessions do not pass `ANTHROPIC_API_KEY` through.
