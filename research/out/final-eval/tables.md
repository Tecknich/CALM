### Leave-one-app-out, per fold (CALM tree)

| Held-out app | Real / false | LLM | AUROC [95%] | Brier | Brier skill | ECE | Real alerts in low band | False alerts in low band |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Benchmark | 568 / 323 | Claude Opus 5.5 | 0.90 [0.87–0.92] | 0.270 | -0.17 | 0.28 | 0 of 568 (0%) | 9 of 323 (3%) |
|  |  | GPT-6.2 Astra | 0.84 [0.81–0.87] | 0.287 | -0.24 | 0.30 | 0 of 568 (0%) | 4 of 323 (1%) |
|  |  | Gemini 3.8 Flash | 0.93 [0.91–0.95] | 0.206 | +0.11 | 0.24 | 0 of 568 (0%) | 4 of 323 (1%) |
| bWAPP | 189 / 22 | Claude Opus 5.5 | 0.89 [0.74–1.00] | 0.156 | -0.67 | 0.16 | 30 of 189 (16%) | 19 of 22 (86%) |
|  |  | GPT-6.2 Astra | 0.92 [0.75–1.00] | 0.450 | -3.82 | 0.45 | 92 of 189 (49%) | 19 of 22 (86%) |
|  |  | Gemini 3.8 Flash | 0.98 [0.94–1.00] | 0.072 | +0.23 | 0.08 | 13 of 189 (7%) | 19 of 22 (86%) |
| DVWA | 31 / 47 | Claude Opus 5.5 | 0.83 [0.66–1.00] | 0.332 | -0.38 | 0.43 | 0 of 31 (0%) | 1 of 47 (2%) |
|  |  | GPT-6.2 Astra | 0.79 [0.59–1.00] | 0.433 | -0.81 | 0.51 | 0 of 31 (0%) | 1 of 47 (2%) |
|  |  | Gemini 3.8 Flash | 0.88 [0.79–0.97] | 0.392 | -0.64 | 0.48 | 0 of 31 (0%) | 1 of 47 (2%) |
| Mutillidae | 30 / 11 | Claude Opus 5.5 | 0.74 [0.48–1.00] | 0.169 | +0.14 | 0.25 | 0 of 30 (0%) | 2 of 11 (18%) |
|  |  | GPT-6.2 Astra | 0.99 [0.95–1.00] | 0.141 | +0.28 | 0.15 | 0 of 30 (0%) | 2 of 11 (18%) |
|  |  | Gemini 3.8 Flash | 0.88 [0.77–1.00] | 0.141 | +0.28 | 0.15 | 0 of 30 (0%) | 2 of 11 (18%) |
| WAVSEP | 774 / 40 | Claude Opus 5.5 | 0.90 [0.73–0.98] | 0.021 | +0.55 | 0.02 | 0 of 774 (0%) | 25 of 40 (62%) |
|  |  | GPT-6.2 Astra | 0.88 [0.66–0.97] | 0.022 | +0.52 | 0.03 | 0 of 774 (0%) | 25 of 40 (62%) |
|  |  | Gemini 3.8 Flash | 0.90 [0.69–0.98] | 0.031 | +0.34 | 0.04 | 0 of 774 (0%) | 25 of 40 (62%) |
| All five pooled | 1592 / 443 | Claude Opus 5.5 | 0.90 [0.86–0.93] | 0.159 | +0.07 | 0.16 | 30 of 1592 (2%) | 56 of 443 (13%) |
|  |  | GPT-6.2 Astra | 0.83 [0.76–0.88] | 0.201 | -0.18 | 0.20 | 92 of 1592 (6%) | 51 of 443 (12%) |
|  |  | Gemini 3.8 Flash | 0.91 [0.88–0.94] | 0.128 | +0.25 | 0.14 | 13 of 1592 (1%) | 51 of 443 (12%) |

### Held-out apps, shipped tree files

| App | Real / false | LLM | AUROC [95%] | Brier | Brier skill | ECE | Real alerts in low band | False alerts in low band |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Juice Shop | 6 / 67 | Claude Opus 5.5 | 0.98 [0.93–1.00] | 0.041 | +0.46 | 0.11 | 2 of 6 (33%) | 67 of 67 (100%) |
|  |  | GPT-6.2 Astra | 0.67 [0.27–1.00] | 0.283 | -2.75 | 0.46 | 2 of 6 (33%) | 14 of 67 (21%) |
|  |  | Gemini 3.8 Flash | 0.92 [0.65–1.00] | 0.053 | +0.30 | 0.16 | 1 of 6 (17%) | 66 of 67 (99%) |
| NodeGoat | 19 / 20 | Claude Opus 5.5 | 1.00 [1.00–1.00] | 0.191 | +0.23 | 0.29 | 0 of 19 (0%) | 5 of 20 (25%) |
|  |  | GPT-6.2 Astra | 0.55 [0.34–1.00] | 0.301 | -0.21 | 0.35 | 0 of 19 (0%) | 1 of 20 (5%) |
|  |  | Gemini 3.8 Flash | 0.55 [0.41–1.00] | 0.476 | -0.90 | 0.55 | 9 of 19 (47%) | 3 of 20 (15%) |

### Real alerts missed, false alerts removed, if everything scoring below t is dismissed

| Test set | LLM | t = 0.1 | t = 0.2 | t = 0.3 | t = 0.5 | t = 0.7 |
| --- | --- | --- | --- | --- | --- | --- |
| Leave-one-app-out pooled (1592 real, 443 false) | Claude Opus 5.5 | 2% missed, 6% removed | 2% missed, 12% removed | 2% missed, 13% removed | 2% missed, 16% removed | 4% missed, 27% removed |
|  | GPT-6.2 Astra | 6% missed, 6% removed | 6% missed, 12% removed | 6% missed, 12% removed | 6% missed, 12% removed | 6% missed, 25% removed |
|  | Gemini 3.8 Flash | 1% missed, 12% removed | 1% missed, 12% removed | 1% missed, 12% removed | 3% missed, 12% removed | 7% missed, 26% removed |
| Juice Shop (6 real, 67 false) | Claude Opus 5.5 | 0% missed, 21% removed | 0% missed, 78% removed | 33% missed, 100% removed | 33% missed, 100% removed | 33% missed, 100% removed |
|  | GPT-6.2 Astra | 0% missed, 21% removed | 0% missed, 21% removed | 33% missed, 21% removed | 33% missed, 21% removed | 50% missed, 100% removed |
|  | Gemini 3.8 Flash | 0% missed, 21% removed | 17% missed, 99% removed | 17% missed, 99% removed | 17% missed, 99% removed | 67% missed, 99% removed |
| NodeGoat (19 real, 20 false) | Claude Opus 5.5 | 0% missed, 5% removed | 0% missed, 25% removed | 0% missed, 25% removed | 0% missed, 25% removed | 0% missed, 40% removed |
|  | GPT-6.2 Astra | 0% missed, 5% removed | 0% missed, 5% removed | 0% missed, 5% removed | 0% missed, 5% removed | 58% missed, 40% removed |
|  | Gemini 3.8 Flash | 0% missed, 5% removed | 47% missed, 15% removed | 47% missed, 15% removed | 47% missed, 15% removed | 47% missed, 15% removed |

### Against baselines (AUROC / false positives removed with 95% of real alerts kept / ECE)

| Model | Benchmark | bWAPP | DVWA | Mutillidae | WAVSEP | All five pooled | Juice Shop | NodeGoat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZAP alone (no-LLM tree) | 0.42 / 10% / 0.31 | 0.91 / 0% / 0.09 | 0.51 / 4% / 0.59 | 0.92 / 27% / 0.27 | 0.45 / 0% / 0.28 | 0.60 / 0% / 0.28 | 0.74 / 18% / 0.44 | 0.97 / 45% / 0.32 |
| Teammate's 528-row fallback | 0.96 / 31% / 0.10 | 0.93 / 64% / 0.09 | 0.93 / 51% / 0.29 | 0.98 / 82% / 0.20 | 0.77 / 18% / 0.08 | 0.95 / 76% / 0.05 | 0.71 / 21% / 0.20 | 0.67 / 10% / 0.29 |
| Claude Opus 5.5, raw verdict | 0.92 / 14% / 0.13 | 0.81 / 9% / 0.24 | 0.80 / 19% / 0.20 | 0.83 / 18% / 0.08 | 0.93 / 20% / 0.06 | 0.91 / 17% / 0.07 | 1.00 / 99% / 0.14 | 1.00 / 100% / 0.28 |
| Claude Opus 5.5, CALM tree | 0.90 / 27% / 0.28 | 0.89 / 45% / 0.16 | 0.83 / 21% / 0.43 | 0.74 / 18% / 0.25 | 0.90 / 62% / 0.02 | 0.90 / 31% / 0.16 | 0.98 / 94% / 0.11 | 1.00 / 100% / 0.29 |
| GPT-6.2 Astra, raw verdict | 0.88 / 1% / 0.11 | 0.59 / 0% / 0.31 | 0.77 / 0% / 0.21 | 0.92 / 0% / 0.07 | 0.89 / 5% / 0.03 | 0.87 / 1% / 0.06 | 0.73 / 19% / 0.34 | 0.75 / 20% / 0.05 |
| GPT-6.2 Astra, CALM tree | 0.84 / 20% / 0.30 | 0.92 / 86% / 0.45 | 0.79 / 2% / 0.51 | 0.99 / 100% / 0.15 | 0.88 / 62% / 0.03 | 0.83 / 4% / 0.20 | 0.67 / 21% / 0.46 | 0.55 / 25% / 0.35 |
| Gemini 3.8 Flash, raw verdict | 0.88 / 1% / 0.11 | 0.49 / 0% / 0.40 | 0.68 / 0% / 0.28 | 0.88 / 0% / 0.06 | 0.87 / 0% / 0.03 | 0.85 / 0% / 0.08 | 0.73 / 19% / 0.35 | 0.72 / 10% / 0.08 |
| Gemini 3.8 Flash, CALM tree | 0.93 / 19% / 0.24 | 0.98 / 86% / 0.08 | 0.88 / 2% / 0.48 | 0.88 / 18% / 0.15 | 0.90 / 82% / 0.04 | 0.91 / 26% / 0.14 | 0.92 / 21% / 0.16 | 0.55 / 5% / 0.55 |
