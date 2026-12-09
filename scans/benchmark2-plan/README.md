# Benchmark v5 rescan — plan and commands (desktop run on RawArch)

Why: the first cloud Benchmark scan only reached 737 of 2,740 test cases, because tests whose input is a cookie or
a header were never fed that input. This plan replays every test case with its real input vector, then active-scans
the injection rules. It should add same-class FPs and the command-injection cases the first run missed.

## Files
- `benchmark-rescan.yaml` — ZAP Automation Framework plan. A `requestor` job of 1,639 seed requests (built from the
  crawler XML: each test's real GET/POST params, headers and cookies), then `passiveScan-wait`, then `activeScan`
  on the injection rules at strength HIGH / threshold LOW, then two reports. Context + target URL in the plan:
  `https://host.docker.internal:8443/benchmark/`.
- `benchmark-crawler-http.xml` — the source for those requests (BenchmarkJava 1.2 `data/`), in case you regenerate.
- `run_scan.sh` — the cloud wrapper; its `benchmark2` branch just runs the plan with no auth. Optional on desktop.

## 1. Start Benchmark
In your BenchmarkJava checkout (the app serves HTTPS on 8443):

```
mvn package cargo:run -Pdeploy -Drunenv=remote
```

This serves `https://localhost:8443/benchmark/`. Leave it running.

## 2. Target URL the plan expects
The plan points at `https://host.docker.internal:8443/benchmark/`, which is how a ZAP **container** reaches an app
on the host. Pick one:
- **ZAP in Docker** (matches the plan as-is): add `--add-host host.docker.internal:host-gateway` to the run, no edit
  needed.
- **ZAP on the host** (ZAP desktop or `zap.sh`): change both the context `urls`/`includePaths` and the `requestor`
  job's `targetUrl`/`url` fields from `host.docker.internal` to `localhost`. A sed does it:
  `sed -i 's/host.docker.internal/localhost/g' benchmark-rescan.yaml`.

## 3. Run the scan
ZAP 2.17.1. Docker form (plan unedited):

```
docker run --rm --add-host host.docker.internal:host-gateway \
  -v "$PWD":/plans:ro -v "$PWD/out":/out \
  zaproxy/zap-stable zap.sh -cmd -silent \
  -config scanner.injectable=27 -config scanner.scanHeadersAllRequests=false \
  -autorun /plans/benchmark-rescan.yaml
```

The plan writes reports to `/out` (its report jobs use `reportDir: /out`). ~30–45 min at HIGH strength.

## 4. Output files to send back
The plan produces:
- `alerts.json` — `traditional-json-plus` (includes each alert's request and response). **This is the one I need.**
- `alerts-plain.json` — `traditional-json` (smaller, no messages).

Put `alerts.json` (and `alerts-plain.json` if easy) under `CALM/scans/benchmark2-plan/results/` and tell this
thread. I'll label it as **v5**: fold it in under scan name `benchmark-rescan`, dedupe by `record_id` against the
first Benchmark scan (keeping the row that carries the request and response), and save v5 next to v1–v4.

Note: the `requestor` job seeds URLs but ZAP still needs TLS to the app; the app's cert is self-signed, which ZAP
accepts by default. If the active scan finds zero new cases, check that step 2's target URL matches how ZAP reaches
the app.
