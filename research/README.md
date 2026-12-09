# CALM research: model comparison

This is offline research code. It is not shipped with the add-on and may use pip packages (`requirements.txt`). The engine's no-pip rule still applies to `app/` and `pipeline/`.

`calm_research/train_compare.py` trains LightGBM, XGBoost and `pipeline/gbdt.py` on the same `calm-label/1` rows. Those rows come from the dataset pipeline's scans and labeler. This folder does no scanning or labeling of its own, so there is one dataset format.

It reuses `pipeline/` rather than repeating it:
- weighting: `weights()` gives every app equal weight, with TP and FP balanced within each app, tier B at 0.5 and tier C never trained on
- group checks: `phase2.validate_groups`
- metrics: `gbdt.metrics`
- calibration rule: isotonic at 500 or more calibration rows, Platt below

What it adds:
- LightGBM and XGBoost next to the stdlib trees
- two feature sets:
  - `base14` is the 14 prototype features, the same as pipeline's baseline.
  - `zapmeta` adds ZAP's rule, CWE class, risk, confidence, parameter location, timing-payload flag and response status. It never uses URL path, parameter name, host, app or label fields.
- raw versus calibrated metrics, PR AUC and log loss
- reliability curves (`reliability_<feature set>.png`)
- two evaluations:
  - leave one app out, which is the headline number
  - grouped 5-fold cross-validation, which is in-distribution and optimistic

```sh
pip install -r research/requirements.txt
python3 -I research/calm_research/train_compare.py --rows <labeled.jsonl> --out research/out/baseline
python3 -I -m unittest discover -s research/tests
```
