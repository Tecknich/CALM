# Juice Shop rescan (evaluation-only target)

Why: in the 2026-12-08 cloud scan the Juice Shop target dropped off the network during the active scan (ZAP logged
over 100,000 unknown-host warnings), so that scan raised no injection alerts at all. This kit rescans it on a
machine where Docker stays up.

- `make_plan.py` builds `juiceshop-rescan.yaml`: the same settings as the 2026-12-08 scans (ZAP 2.17.1 release
  rules, strength HIGH, threshold LOW), plus a `requestor` job with 67 ordinary signed-in API requests so the REST
  endpoints are in scope, and a 60 minute active-scan cap.
- `run_juiceshop.sh` (run on the Docker host) does two passes, each on a fresh Juice Shop container:
  `main` (`scanner.injectable=27`, as in training) and `urlpath` (`31`, adds URL path segments, a supplement).
- `inner_scan.sh` runs inside the ZAP container: registers and signs in a test user, fills in the plan, logs target
  health every 15 s to `health.log`, runs ZAP, and removes the session token from the saved plan and log.

Results: `results/<pass>/alerts.json` (with requests and responses), `zap.log`, `health.log`, `target.json`.
Juice Shop is never used for training.
