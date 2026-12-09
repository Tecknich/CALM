# CALM 0.2.11 - UI usability pass

This folder is a copy of `CALM-Linux-0.2.5` (add-on 0.2.10) with a reworked CALM panel.
The original folder is untouched. Only the panel layout and presentation changed; the
analysis, batch, evidence, privacy and review logic is the same code as 0.2.10.

## What changed

**Toolbar instead of a wall of buttons.** The 16 equal-weight buttons are now one row:

- `Analyze All Findings` (accent colour, the main action), `Open Report...`, `Max provider attempts`
- `Results` menu: Batch Report, Resume Batch, Saved Results
- `Tools` menu: Related Findings, Compare Reports, Open Review Handoff, Export Evidence Bundle
- Right side: engine status dot (green connected / red unavailable), Provider, `Setup` menu
  (Readiness Checklist, Test Provider Connection, Refresh Engine Status, Provider Key Setup,
  Configuration Summary)

Menu items enable and disable exactly like the old buttons did.

**One-line status strip.** Shows the session counts and the provider connection state (green when
verified, red when the check fails). The batch progress bar, `Cancel Batch` and `Cancel Preview`
appear only while something is running.

**Findings list.**

- Each row has a coloured stripe for risk (red High, orange Medium, yellow Low, blue Info), the
  finding name, its URL, and the risk plus the CALM verdict in the verdict colour.
- A "26 findings" / "3 of 26 shown" count sits above the list.
- The search box has placeholder text and a clear button.
- Alerts load automatically when the CALM tab opens. An empty list explains what to do and has a
  `Load ZAP Alerts` button.
- The findings column is wider (up to 330 px instead of 240 px).

**Right column, in workflow order.** Analyze (mode, Analyze Finding, Preview Evidence) >
Assessment (verdict, certainty, explanation, evidence quality) > Human review (decision, notes,
Save Review). The redundant `Inspect Request/Response` buttons were removed because the evidence
tabs do the same thing. The column no longer opens scrolled halfway down.

**Smaller fixes.**

- Tooltips on every action and evidence tab.
- Captions and notes are smaller and muted.
- Colours come from the active ZAP theme, so light and dark themes both work.
- No HTML rendering of alert text. Names and URLs come from scanned targets, so they stay plain text.

## Open Report loads, it does not analyze

`Open Report...` now loads the report's findings into the Findings list and stops. Nothing is
analyzed or sent until you choose `Analyze Finding` or `Analyze All Findings`.

- Report rows appear in the list like session alerts, with the same risk stripe, verdict and
  search.
- Before, they were analyzed and the results went only to the Batch Report.
- Opening another report replaces the previous one.
- `Resume Batch` still re-opens a saved report and continues its batch.
- Alerts-only ZAP JSON reports carry no raw HTTP, so the Request/Response tabs say so. The
  Classifier returns Uncertain for those rows by design. Your LLM analyzer works from the alert
  data.
- Fixed: analyzing a single report row used to fail with "CALM unavailable", because report IDs
  (`report-row-N`) were parsed as integers.

## Findings sources: live alerts, live reports, Clear

The findings list now shows one source at a time, named under the "Findings" heading: live ZAP
session alerts, one imported report, or nothing (after Clear). Live alerts and report rows are no
longer mixed, so `Analyze All Findings` analyzes whatever the list shows without asking.

- **Analyze in CALM** (right-click in ZAP's Alerts tab) analyzes the selected alerts with the
  requests and responses ZAP recorded. Selecting a group node takes all of its instances.
  **Show in CALM** (one alert) replaces "Import selected alert into CALM".
- **Import Report...** (toolbar; replaces both Open Report and Import Last Report) lists every
  JSON report written since ZAP started, newest first, with its time, folder and whether it carries
  requests and responses. It looks in each folder the Reports add-on used this run, ZAP's report
  folder, folders of reports opened earlier, and your home folder. Browse... opens any other file
  or evidence bundle; with no reports from this run it goes straight to the file chooser.
- **Clear Findings** empties CALM's list, results and evidence panes. ZAP's alerts and saved batch
  reports are not touched. It asks first when there are results. `Load ZAP Alerts` (shown in the
  empty list) brings the live alerts back.
- Reports made with "Traditional JSON Report with requests and responses" now import their HTTP
  exchanges, so those rows can be scored instead of always coming back UNCERTAIN. The report
  size limit went from 4 MB to 64 MB because those reports are larger.
- Rows from a report generated in this session keep their ZAP alert ID. When that ID still names a
  live alert with the same rule, URL and parameter, CALM takes the request and response from ZAP
  for that row, even from an alerts-only report.
- Importing an alerts-only report with no HTTP evidence at all shows a warning that explains
  which template or live route to use.
- Fixed: imported rows lost ZAP's "other info", because the report calls it `otherinfo`.
- Tools > "CALM: Import alert by ID..." is unchanged.

## LLM mode runs your Claude analyzer

With **LLM** mode and provider **Anthropic**, `Analyze Finding` (and LLM batches) now runs
`../CALM/claude_api_test.py`: your system prompt, model (`claude-opus-5-5`) and `web_fetch` tool.
OpenAI and the Classifier are unchanged.

How it fits together:

- `CALM/calm_adapter.py` (new, in your repo) runs with `CALM/.venv`. It calls your unmodified
  `claude_Test.analyze()` against a capturing client to get the exact request, then sends it with
  the SDK. It adds:
  - server-side refusal fallback (`fallbacks: "default"`)
  - `pause_turn` continuation and refusal / `max_tokens` checks
  - removal of `web_fetch` when the target is not a public host (127.0.0.1, localhost, *.lan),
    because Anthropic's servers cannot reach it
- `app/engine/user_analyzer.py` (stdlib) runs the adapter. It sends the finding as ZAP
  alerts-endpoint JSON, redacted by CALM's redactor, and maps your report back to one verdict:
  - `likely_false_positives` -> Likely false positive, with certainty = `false_positive_likelihood`
  - `uncertain_needs_manual_review` -> Uncertain
  - `accepted_risk_or_noise`, or not listed -> Likely true positive
  - `how_to_confirm` becomes the next action
- The preview/approve step still applies. It shows your exact request, and the engine refuses to
  send anything that differs from the approved hash. Your analyzer judges from alert data and can
  check the live site, so CALM's HTTP-exchange evidence gate is skipped for it.
- The key comes from `CALM/.env`, or from `launch.py --ask-key` when given.
- Analyze calls may take up to 16 minutes before the add-on gives up (was 90 s).
- The panel shows "LLM uses your claude_api_test.py (claude-opus-5-5)" under the mode buttons.

The installer points the engine at a sibling `CALM` folder automatically. Use
`--analyzer-dir /path` to point it elsewhere, or `--analyzer-dir none` for the built-in Claude path.

Verified with one live call on a local test finding (14 s, about 1.5K tokens, about $0.04):
`/health`, `/preview`, approve, then `/analyze` returned a verdict from your report. That run had
no `web_fetch` because the target was 127.0.0.1. The new panel caption was not checked in the UI.

## Install

Close ZAP, then from this folder:

```sh
sh install.sh --zap-closed
```

The installer verifies `SHA256SUMS.json`, backs up the installed 0.2.10 add-on to
`~/.local/share/calm/backups/`, and replaces it with `calm-alpha-0.2.11.zap`. To go back, run
`install.sh` from the original `CALM-Linux-0.2.5` folder.

## Rebuild from source

`src/` holds the Java source, decompiled from the 0.2.10 add-on with CFR 0.152 and repaired so it
compiles. That covers generic types, anonymous-class captures, and two reordered assignments
checked against the bytecode. No Gradle is needed:

```sh
sh build.sh            # compiles against /usr/share/zaproxy, writes build/calm-alpha-<version>.zap
cp build/calm-alpha-0.2.11.zap .
```

`build.sh` copies the new `.zap` to this folder and pins its hash in `SHA256SUMS.local.json`
(gitignored), which the installer reads alongside `SHA256SUMS.json`. Building no longer changes
tracked files. The version lives in `src/main/resources/ZapAddOn.xml`, and `install.py` refers to the
package filename.

## Verified

Tested in a ZAP 2.17.0 instance with a separate profile and CALM data directory, using 26 passive
alerts from a local test page:

- The list loads automatically on startup.
- Selecting a finding fills the summary and request.
- Classifier `Analyze Finding` renders the verdict.
- `Analyze All Findings` runs the batch with progress and colours every row.
- Search filters the list ("3 of 26 shown").
- Every toolbar menu opens and triggers its original action.

Not tested: LLM/Hybrid with a real provider key, Open Report, Compare Reports and dark theme.
