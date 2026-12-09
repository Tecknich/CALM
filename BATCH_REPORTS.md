# Analyze a whole report in CALM 0.2.10

Choose Classifier, LLM or Hybrid and the provider first. Use Refresh to check the engine connection. Classifier is local and needs no API key. LLM/Hybrid require the selected provider's key; launch guidance is in CLAUDE_SETUP.md.

## All findings in the current ZAP session

Click **Analyze All Findings**. CALM pulls all alert instances currently in ZAP, so you do not need to select each one. The confirmation shows the number of findings, chosen mode/provider and external-call notice. Every finding uses its own linked evidence and normal evidence gates; CALM does not combine unrelated findings into one model prompt. Findings added by ZAP after the queue starts are not included until another run.

The queue runs one finding at a time. **Cancel Batch** stops before the next finding; an in-flight request may finish and may already incur a provider charge. A failed analysis stops the queue without retrying; the report distinguishes completed, failed and not-processed findings. Changing ZAP sessions also stops the queue and prevents old results from being applied to the new session. Mode and provider changes are disabled during processing.

## A saved report

Click **Open Report** and choose a **ZAP JSON** report (not HTML, PDF or XML). Supported layouts are the alerts API's `alerts[]` object and standard exported `site[].alerts` (also a single site object). Grouped report instances are expanded into individual rows, retaining their own URLs/evidence. Files are limited to 4 MB and 10000 expanded findings; larger reports must be split deliberately. Nothing is silently truncated.

Standard saved reports generally do not contain verifiable raw HTTP history. Imported message IDs are never used to fetch history from the currently open ZAP session. Local row references are labeled `report-row-N`, with original IDs retained separately in provenance. These local references are not claimed as original ZAP IDs. Missing evidence stays missing and therefore yields UNCERTAIN under the existing gates. No target is fetched, no scan is run and no evidence is invented. For a more informative analysis, open the original ZAP session with its linked history and use Analyze All Findings.

## Read and save the combined result

After a run, click **Batch Report**. The sortable table lists every finding's reference, name, URL, processing status and verdict. Select any row to inspect its complete advisory result, evidence-quality flags and provenance. Successful current-session results are also available in CALM's finding list; individual analysis remains available.

**Export advisory JSON** saves the whole combined report to a new filename you choose; existing files are not overwritten. URLs, finding metadata and advisory evidence can be sensitive. The combined report checkpoints locally and the latest batch restores after restart. Analyze All Findings/Open Report start fresh work; Resume Batch reuses only matching completed results. See SAVED_RESULTS_AND_RESUME.md, including the handling of interrupted requests that might already have been charged.

LLM/Hybrid can make up to one external model request per evidence-eligible finding and incur charges. Missing-evidence findings may make no provider call. There are no automatic retries or web-fetch tools. A confirmation is shown before starting; cancellation cannot undo a call already sent. CALM remains advisory-only: no automatic suppression, risk/confidence changes, write-back or automatic human review. SARD114 human review remains NOT PERFORMED; Phase 2/Hybrid remain Experimental and not independently validated. Ask CALM stays disabled.

## Developer validation

`sh gradlew build jarZapAddOn` runs the offline Java batch/report checks as part of `check`. `python3 -B -m unittest discover -s tests -v` runs the provider tests. The deterministic engine self-check must use a scratch CALM_DATA directory. Frozen inference files and prior releases are preserved. See VALIDATION.md for results and limitations; native Linux UI and live provider calls are not established by these offline checks.
