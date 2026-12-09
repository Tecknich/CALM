# Benchmark rescan (v5): run notes, RawArch desktop, 2026-12-08

- ZAP 2.17.1 (`zaproxy/zap-stable:2.17.1`), only `ascanrules-release-84` installed (no beta or alpha ascan add-ons), pscan 10116 off.
- Benchmark: `owasp/benchmark:latest` image (`runRemoteAccessibleBenchmark.sh`), on a user Docker network `calm-net` with network alias
  `host.docker.internal`, so the plan ran **unedited** (host port 8443 was already in use on this machine).
- ZAP run: `docker run --rm --network calm-net ... zap.sh -cmd -silent -config scanner.injectable=27 -config scanner.scanHeadersAllRequests=false -autorun benchmark-rescan.yaml`
- **DNS fix:** Benchmark's cmdi tests run `ping <value>`, and each failed lookup took ~2 s against the LAN resolver.
  That stalled the scan and would skew time-based checks. I set the Benchmark container's `/etc/resolv.conf` to
  `nameserver 127.0.0.1` (lookups fail instantly; the app needs no outbound DNS), then restarted the scan from scratch. All results are from the clean run.
- Plan warning: `Unrecognised active scan rule ID for job activeScan : 40015`. LDAP injection is not in ascanrules-release in 2.17.1, so it was not scanned.
- `alerts.json` / `alerts-plain.json`: the plan as given. Active scan took 5 min 32 s. 1,420 alert instances.
- Rule 90020 (Command Injection) raised **0** alerts. Benchmark ESAPI-encodes the command output (`root&#x3a;x...`), so content
  matching fails, and in 2.17 time-based detection is a separate release rule, **90037**.
- `supplement-cmdi-timing/`: the same plan with only 90037 enabled (a release rule). 56 alerts.

Scored against expectedresults-1.2.csv (distinct test cases):

| rule | tests alerted | real vulns | same-class FPs |
|---|---|---|---|
| 40018 SQLi | 382 | 303 | 79 |
| 40012 XSS reflected | 139 | 139 | 0 |
| 6 Path traversal | 27 | 26 | 1 |
| 90037 Cmd injection (timing, supplement) | 56 | 56 | 0 |
