# Juice Shop rescan, run 2: throttled, 60-minute cap (superseded by results/main)

Run on the Docker host (Arch Linux, 31 GB RAM), 2026-12-09 UTC.

- ZAP 2.17.1, `zaproxy/zap-stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c`
- Juice Shop 20.5.0 (`app-version.json`), `bkimminich/juice-shop@sha256:4ad6595d7d2163136f8e54aaf6a38dea37aa1d470f46cd4da1160e659f6ccccd`

## Main pass (injectable=27), complete
- Run 01:51–02:53 UTC (62 min): spider found 1,379 URLs (25 s), AJAX spider 269 URLs (30 s), then 60 min of active scan
- Health log: 246/246 checks returned 200. restart_count 0
- **The injection rules never started.** ZAP's statistics show these active rules ran: 6 Path Traversal (20 min cap reached, 92,878 requests), 7 Remote File Inclusion (20 min cap reached, 109,080), 10048 Shellshock (35,400), 20017 and 20018 (CVE-2012-1823), 20015 Heartbleed, 10045 Source Code Disclosure. Then the 60 min cap ended the scan. The scan sent 241,805 requests, most of them to recursive spider URLs (`/assets/public/assets/public/...`).
- Alerts: 22 types, 69 instances (see `main/alerts-plain.json`). The only active-scan alert is Path Traversal (2).

## Urlpath pass (injectable=31), stopped early
It was stopped about 10 minutes in, before the active scan had produced anything, because it had the same coverage problem. Only the setup files and logs are kept. `zap.log` and `plan.yaml` had the session token scrubbed by hand because the pass ended before the script's own scrub ran.

The kit changes are listed in `../RUN-NOTES.md`.
