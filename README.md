# CALM Linux 0.2.10 alpha - all cumulative updates

Includes Claude/OpenAI provider selection, individual and whole-session analysis, saved ZAP JSON report import, progress/cancel/report export, private saved results, safe batch resume, filters and search. No automatic alert suppression or write-back; Phase 2/Hybrid are Experimental and not independently validated. Ask CALM stays disabled; SARD114 human review NOT PERFORMED.

Requirements: Linux, ZAP 2.17+, Java 17+ runtime, Python 3.10+. No pip dependencies. JDK 17+ is needed only to rebuild Java from the separate developer source.

Start ZAP once, then close every ZAP window. From the extracted package:
```sh
sh install.sh --zap-closed
```
Start ZAP, then add your own Anthropic, OpenAI or Gemini key under Tools > Options > CALM > API keys. With "Remember" on it goes to your OS keyring (Secret Service via `secret-tool`, e.g. GNOME Keyring or KWallet); otherwise it lasts for this ZAP session. Without a key, use Classifier. `python3 launch.py --provider Anthropic --ask-key` still works and its key takes precedence. For a custom launcher add `-- /path/to/zap.sh`; for a custom profile add `--zap-home /your/profile` to install.sh. Default profile is ~/.ZAP; find your actual profile through ZAP Help > Support Info. Optional --port 8877 changes the default bridge port. Keep the same XDG environment when launching ZAP.

CALM never writes a plaintext key to its own files; see SECURITY_AND_PRIVACY.md (API keys). Selected evidence can be sent externally in LLM/Hybrid and incur charges; redaction is best-effort. Key presence is not a verified API connection. See CLAUDE_SETUP.md.

Use Analyze All Findings for the current session or Open Report for saved ZAP JSON. Standard saved reports lack raw HTTP history and remain UNCERTAIN where evidence gates require it. Batch Report shows/exports all outcomes. Resume Batch reuses matching completed work; uncertain interrupted calls are held for review. Fresh analysis can repeat paid requests. See BATCH_REPORTS.md and SAVED_RESULTS_AND_RESUME.md.

Private data: ${XDG_DATA_HOME:-$HOME/.local/share}/calm/data (engine.log, logs/decisions.jsonl, workspace/). Do not share it. Installation retains local data and backs up previous add-ons. Uninstall through ZAP Manage Add-ons; local data remains. Changed engine signatures invalidate old result cache matches while preserving historical files.

Native Linux startup/UI/permissions remain unverified; see VALIDATION.md. No research scans or provider calls were made for packaging. Existing releases and frozen inference/research outputs are preserved.

0.2.10 adds exact outbound evidence preview/field omissions, related groups, first-run readiness, and interface cleanup. Read PRIVACY_AND_READINESS.md. Cumulative features include Next Evidence guidance, Compare Reports, review notes and handoff, a synthetic Test Connection action, and batch totals. See WORKFLOW_UPGRADES.md. Cumulative features include a Maximum provider attempts per batch control (default 10; failed attempts count), Saved Results for the latest 50 batches, and Export Evidence Bundle for linked raw HTTP evidence. Open Report imports bundles or ordinary ZAP JSON. Resume explicitly starts a new limit. Individual analysis is outside batch ceilings. Read EVIDENCE_BUNDLES.md before sharing sensitive traffic.
