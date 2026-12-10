# Saved results, resumable batches and filters — 0.2.10 alpha

## Switching mode keeps results

CALM keeps every result per finding and per analysis setting: Classifier, LLM, and Hybrid, with LLM and Hybrid results also kept separately for each provider and model. Switching mode or provider no longer throws earlier results away. When you switch back, the findings list, the counts and the selected finding show the results already made for that setting at once, and nothing is sent to a provider.

Each result is also saved on disk in `data/workspace/` (see below). When a mode, provider or report is selected, CALM looks up saved results for the loaded findings locally, so results from a batch, from single analyses, or from an earlier ZAP run (same saved session, or the same imported report) come back without being analyzed again. A finding whose evidence or engine changed since its result was saved shows as not analyzed instead of showing the old result.

A fresh result is only made when you ask for one. With a saved result shown, the button reads **Re-analyze Finding** and, for LLM and Hybrid, asks before sending a new request. **Analyze All Findings** asks whether to reuse the saved results and analyze only the rest, or analyze every finding again.

## Saved results

CALM now automatically checkpoints completed single-finding and batch assessments locally under its installed `data/workspace/` directory. Batch metadata and individual row checkpoints are saved separately, so a completed row survives interruption without repeatedly rewriting an entire report. No API key, bridge token or raw HTTP request/response is stored in these new checkpoints. Finding URLs, metadata and advisory evidence snippets remain sensitive. The existing engine decision/review log is separate and unchanged.

After reopening ZAP, **Batch Report** restores the last checkpointed batch as historical results. Reopening the original saved ZAP session and selecting a finding can restore its saved assessment after CALM checks fresh evidence and settings. Choose the same analysis mode/provider used originally. Unsaved ZAP sessions deliberately use a temporary identity and cannot be matched across restarts: save your ZAP session if you need to resume it later. Moving/renaming a saved session may also invalidate its identity; CALM chooses a fresh analysis over guessing a match.

Reuse requires the same session/source, complete selected evidence, mode, selected provider/model (for LLM/Hybrid), and engine code/configuration/model/prompt signature. Changing any of those prevents reuse. Object-key ordering alone does not invalidate evidence. A model alias changing remotely cannot be detected locally; use a fresh analysis when you need a new provider result. A restored result is advisory history, not a new assessment or evidence that a vulnerability is fixed.

## Resume a batch

1. Open the original saved ZAP session, or have the same saved JSON report available.
2. Select the saved batch's mode/provider/model. Its settings appear in Batch Report.
3. Click **Resume Batch**. For an imported report, CALM asks you to select the original JSON file again; report contents must match. It does not retain the original report's raw input on disk.
4. Read the confirmation and start. Matching completed results are reused locally. New or changed findings are analyzed. New current-session alerts can join the resumed queue; deleted alerts are absent.

**Analyze All Findings** and **Open Report** still start fresh analyses. Use **Resume Batch** to reuse compatible completed results. A fresh run can repeat previously paid requests, as stated in its confirmation.

Before a new finding is sent, CALM durably marks its checkpoint IN_FLIGHT. If the response is lost or CALM exits before it can safely save the result, the provider might already have charged for that request. Resume holds such rows as **INTERRUPTED_REVIEW**, without automatically sending them again. The combined batch shows NEEDS_REVIEW if these remain. Check the provider's records before deliberately starting a fresh analysis. Known completed results saved before the interruption take precedence over the in-flight marker. Exactly-once billing cannot be guaranteed across network failures, damaged storage, or deliberate fresh runs.

If checkpoint storage cannot be initialized, the batch does not start. Invalid/corrupt saved state is never trusted for result reuse. Checkpoints use atomic file replacement; Linux code requests directory mode 0700 and file mode 0600. The filesystem must support atomic replacement. Windows uses the directory's inherited account permissions. Neither the application nor these tests establish protection against another process running as your own account. Multi-instance/profile use shares a latest-batch pointer; context/evidence keys prevent unrelated result reuse, but the most recently started batch is the one restored by the UI.

## Filters and sorting

Both the findings list and Batch Report offer **All**, **Uncertain**, **Missing evidence**, **Failed / unfinished**, **High risk**, and **Completed**, plus literal, case-insensitive text search. Missing-evidence/uncertain filters use known assessment results; findings that have not been inspected/analyzed may have unknown evidence quality. Saved single-finding results are restored when that finding is inspected, not assumed current solely from an alert ID. Failed/unfinished includes held interrupted requests.

Batch Report column headings sort the results. Selecting High risk also sorts the report by numeric risk descending. Selecting a filtered report row still opens the correct original result. Export saves the entire combined report, not just the filtered subset. No filter suppresses or changes a ZAP alert.

## Validation and scope

Automated Java checks cover restart restore, changed evidence, session/mode/provider/model/engine mismatch, partial-batch recovery, completed/unknown-request handling, corrupt state and filter matching. Existing Java batch/report checks, Python provider tests and the engine self-check remain part of validation. No research scan or real provider request is needed for these tests. Native Linux startup, filesystem permissions and visual UI checks still require a real Linux acceptance test. Prior releases and frozen inference/research artifacts remain preserved. Phase 2/Hybrid are Experimental and not independently validated; Ask CALM remains disabled; SARD114 human review NOT PERFORMED.

### Storage and cleanup

Each saved result is one small JSON file (a few KB) in `data/workspace/`; raw requests and responses are not stored. Once per ZAP run, after the engine connects, CALM removes saved single results that can't be used any more: results made by a different engine version (an engine update changes the signature that every result is keyed on), results older than 90 days, and then the oldest results while the folder is over 500 MB. Batch reports are kept for the 50 newest batches; a batch that falls off the Saved Results list is deleted with its row checkpoints. The status line says when anything was removed.

**Setup > Clear Saved Results...** deletes every saved result and batch report after showing how many files and how much space they use. Every finding then shows as not analyzed in every mode. ZAP's alerts, exported reports and the review/decision log are not changed.

## Saved Results dashboard and batch ceilings (0.2.10)
Saved Results lists the latest 50 batches in the local workspace. Open Results views the chosen report; Resume Selected requires its matching original ZAP session or saved report. Historical files are retained when an item falls off the list. Single-finding results restore on inspection rather than appearing as separate dashboard entries.

Parallel requests (default 6, 1 to 16) sets how many findings a batch sends to the provider at the same time. Each finding is sent at most once: the engine reserves it durably before calling the provider, against a ceiling equal to the number of findings in the batch, and a failed request still consumes its reservation. If the provider answers that it is rate limited or overloaded (HTTP 429, 529) or has a temporary server error (500, 502, 503, 504), the engine waits (honoring Retry-After, at most 60 s per wait) and sends the same request again, up to 3 more times; providers do not bill those answers. Network failures and timeouts are not retried, because the request may already have been charged. On the first error no new findings are sent; findings already in progress finish. Resume reuses matching results; uncertain interrupted calls remain held for review. (This replaces the earlier Maximum provider attempts field, which stopped a batch after a fixed number of findings.)
