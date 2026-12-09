# CALM 0.2.10 workflow upgrades

CALM remains advisory-only. No workflow suppresses or changes ZAP alerts, runs scans, or marks an absent finding fixed.

## Find the missing evidence
After analysis, open Next Evidence for specific gaps and suggested manual checks. Inspect Request and Inspect Response open the existing evidence tabs; they do not fetch traffic. Standard ZAP report JSON usually lacks raw HTTP. An authorized evidence bundle may carry that traffic. Integrity hashes do not authenticate its author.

## Compare saved reports
Click Compare Reports, choose the older and then newer ZAP JSON report or CALM evidence bundle. CALM compares locally using rule, exact URL, method and parameter. It preserves duplicate counts and labels recurring, changed, new and absent findings. Absence is unverified: different scope or coverage may explain it. Export the comparison as JSON if useful. This makes no provider calls.

## Hand off a review
Open Batch Report, select a finding, then Add/Edit Review Note. Choose retain for review, needs evidence or reviewed advisory. Add a note and optional reviewer name; leave the name blank if no reviewer is known. Export Review Handoff to send assessment summaries and notes, without raw HTTP, cache keys or credentials. URLs and notes may still be sensitive; inspect the file before sharing.

Open Review Handoff imports it into a separate review view. Imported assessments and reviewer statements remain unverified, cannot populate the analysis cache, and cannot be resumed as a paid analysis batch. Import never changes ZAP alerts or establishes independent human review.

## Test Claude or OpenAI
Select the provider and configure your own key and model. Click Test Connection and accept the explicit confirmation to make exactly one synthetic provider request. It sends synthetic text, not findings or notes; it may incur a charge, has no automatic retry, and is outside batch attempt limits. Only a valid response marks the connection verified. Key presence alone is not verification. Local classifier mode needs no key. Connection-test logs contain result metadata, not keys or evidence. Failed responses remain unverified.

## Read batch totals
The report summary separates completed, uncertain (a subset of completed), failed, held for review, unprocessed and reused results. Provider attempts are read from the durable batch reservation counter and include failures; cached or evidence-gated results do not consume an attempt. Unknown counts are shown as unknown, never zero. These are attempt counts, not token or monetary billing. A resumed batch starts a new attempt budget; individual analysis and connection tests are outside that budget.

## Research and validation limits
Phase 2/Hybrid remain Experimental and not independently validated. Ask CALM remains a disabled placeholder. SARD114 human review NOT PERFORMED. Do not edit frozen inference/study outputs. Native Linux installation, startup, permissions, theme and resizing remain unverified. Real provider access requires testing with the owner's account and usable key.
