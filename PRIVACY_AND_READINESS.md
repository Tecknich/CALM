# CALM 0.2.10: interface, privacy and readiness

## Before sharing evidence with a provider
Analyze Finding in LLM/Hybrid mode first opens a local outbound preview. For Analyze All Findings or Open Report, every finding is snapshotted once and gets its own preview. Select each item to inspect the complete JSON request body and destination. Authentication headers and keys are never displayed. Evidence-gated findings show that no provider request will be sent.

Change omissions lets you remove whole fields (title, parameter, attack, evidence, trigger ID, request/response headers or bodies) for the current run. Confirm omissions to regenerate all previews. The read-only view shows exactly the resulting request body; original ZAP evidence remains intact. Any actual change from manual omissions forces the final result to UNCERTAIN, with null confidence. Existing automatic redaction is best-effort and cannot guarantee removal of every secret.

Approve reviewed requests authorizes analysis of those snapshots. The batch confirmation and attempt limit still apply. Cancel or closing the preview sends nothing to a provider. Cancel Preview stops preparation between localhost calls. Preview preparation is bounded at 16 MB; split larger reports. The engine binds approval to evidence, provider, model, analysis mode, omission policy and final request hash, and rejects changed/unapproved eligible input before reserving a paid attempt. A receipt is not proof of human review or a research annotation.

Preview Evidence opens the same local view without requiring a provider key or sending anything. No raw preview or authentication data is saved by CALM. Assessments record outbound request hash and whether input was modified; returned model text and your local reviews may still contain sensitive evidence. Omissions affect provider input, not the original local finding. Different omission policies have separate cache identities. Previewing a resumed batch does not itself spend money; matching saved results are reused only under matching policy/settings. Connection Test remains a separate synthetic request with its own explicit confirmation.

## Related findings
Related Findings groups current session findings by scanner rule (or title fallback), exact origin, method and parameter. Paths and query values may differ. Each member retains its original URL, evidence, verdict and review; nothing is deduplicated, merged or automatically marked reviewed. Batch Report adds a related-group selector alongside existing filters. Older saved reports without group metadata continue to show all rows.

## First-run readiness
The first successful connection opens a local readiness guide once for this release. Readiness can be reopened from the header. It checks front-end/Java, authenticated localhost engine, classifier, selected provider/model and key presence separately. Key presence never means a verified provider connection. Setup and Refresh guide repairs; Test Connection requires an explicit click and may incur a charge. Classifier remains available without a key. No provider call or scan runs automatically.

## Interface
Garbled labels were replaced with readable text. Header controls use a compact grid, the assessment actions use one column, and the assessment panel scrolls vertically on smaller displays. Individual findings and untrusted content stay plain text. Theme/display checks do not establish universal acceptance on every desktop.

## Validation limits
Windows and Linux container engine/installer checks are documented in VALIDATION.md. A Linux container is not a Linux desktop: real Linux ZAP startup/theme/resizing remains unverified. Real Claude/OpenAI calls require the owner's usable key; no key is included. Phase 2/Hybrid Experimental/not independently validated; advisory-only; no suppression/write-back. Ask CALM disabled. SARD114 human review NOT PERFORMED. Frozen inference/study artifacts unchanged.
