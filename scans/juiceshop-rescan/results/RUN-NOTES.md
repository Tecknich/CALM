# Juice Shop rescan: run notes (Docker host RawArch, 2026-12-09 UTC)

Short version: no complete Juice Shop scan has the injection rules in it yet. The kit on this branch has every fix
listed below, and the next run is meant to happen on another machine (John's laptop) with the disk safeguards at the end of this file.

Versions (all runs):
- ZAP 2.17.1, `zaproxy/zap-stable@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c`
- Juice Shop 20.5.0 (`app-version.json`), `bkimminich/juice-shop@sha256:4ad6595d7d2163136f8e54aaf6a38dea37aa1d470f46cd4da1160e659f6ccccd`

## Kit changes (all in this commit)

| Change | File | Why |
|---|---|---|
| Take the user id from `register.json` instead of `/rest/user/whoami` | `inner_scan.sh` | whoami reads its session from a cookie, so with a bearer header it returned no id; `/api/Users/@@UID@@` and the Complaints `UserId` came out empty |
| activeScan `threadPerHost: 4` → `1`, plus `delayInMs: 8` | `make_plan.py`, `juiceshop-rescan.yaml` | Juice Shop heap out-of-memory (see below) |
| 3 context excludes for recursive spider junk | same | see below |
| `maxScanDurationInMins: 60` → `240`, `maxRuleDurationInMins: 20` → `40` | same | in 60 minutes the scan never reached the injection rules |

Strength (HIGH), threshold (LOW), rule set and injectables (27 / 31) are unchanged.

The excludes are added to the existing list and are regexes matched against the full URL:
- `^http://juiceshop:3000/assets/(.*/)?assets/.*`: self-nesting `/assets/public/assets/public/...` and `/assets/assets/...`
- `^http://juiceshop:3000/(profile|b2b|support)/(.*/)?assets/.*`: relative asset links resolved under SPA routes (`/b2b/v2/assets/public/assets/...`)
- `^http://juiceshop:3000/juice-shop/.*`: file paths taken from error-page stack traces (`/juice-shop/build/routes/...`, `/juice-shop/node_modules/express/...`), which are not endpoints

A spider-only dry run with the full plan found 1,509 unique paths, and 1,252 of them match these patterns. The 257 that remain
include all of `/rest`, `/api`, `/ftp`, `/redirect`, `/profile`, `/b2b/v2/orders`, `/snippets`, `/promotion`, `/video`, `/support/logs`,
`/encryptionkeys`, `/metrics` and `/api-docs`. With the excludes, the spider found 389 URLs instead of 1,379 (the AJAX spider still found 270).

## Finding 1: Juice Shop runs out of heap above ~200 req/s

Run 1 used 4 threads. ZAP sent ~450 req/s, and Juice Shop died with `FATAL ERROR: Ineffective mark-compacts near heap limit ...
JavaScript heap out of memory` roughly every 50 s (9 restarts in 10 min; health log 000 during each restart).
I tested this on a separate container with a load generator sending requests to non-existent paths:
- 50 and 120 req/s: memory flat at ~265 MB for 75 s
- ~220 req/s (32 workers): grows ~200 MB/s and dies at the ~4 GB default heap
- v20.4.0 and v19.2.1 behave the same. `--max-old-space-size=12288` only delays the crash (grew to 14.5 GB, then GC thrash).
  `--log-driver none` makes no difference, so log buffering is not the cause.
- After the load stops, memory drops back within ~20 s, so this is GC falling behind under saturation, not a permanent leak.

ZAP with 1 thread still sent ~280 req/s (Juice Shop answers 404s in ~3 ms) and crashed the target. With 1 thread plus 8 ms delay it sent
~30 to 95 req/s, Juice Shop stayed at ~300 to 440 MB, and there were 0 restarts.

## Run 2: `throttled-60min/` (1 thread, 8 ms delay, 60/20 min caps, no excludes)

Main pass complete, the urlpath pass stopped early. See `throttled-60min/RUN-NOTES.md`. The target stayed up (246/246 health checks returned 200),
but only 7 active rules ran: 6 and 7 each used their full 20 minutes on recursive junk URLs, followed by 10048, 20017, 20018, 20015 and 10045. **SQL injection and XSS never started.** 22 alert types / 69 instances.

## Run 3: `main-partial-diskfull/` (all fixes, 240/40 caps), main pass killed by a full root disk

- Active scan started 03:10 UTC. From live packet captures and ZAP thread dumps: Path Traversal and RFI finished in under 20 minutes this time,
  the external-redirect rule was running at ~03:30, and the Persistent XSS spider rule (40016) from ~03:37. That rule sends no traffic; it
  spends its time writing to ZAP's session database.
- At 03:44:45 UTC the root filesystem (`/dev/nvme1n1p3`, 96 GB, where `/var/lib/docker` lives) filled up. Juice Shop crashed on
  `ENOSPC` (its file-stream-rotator logger), and Docker could not restart it ("failed to set up container networking: ... no space
  left on device"). It stayed down from then on (36 health checks returned 000). ZAP kept going (it was in SQL Injection - PostgreSQL time-based at 03:57)
  against the dead target, so every rule after 40016, including 40018 SQL Injection, ran against nothing. I stopped it at ~03:58.
- I can't confirm from a report whether reflected XSS (40012) ran before the outage, because ZAP writes reports only at the end. The packet
  captures put it in the 03:30 to 03:37 window, while the target was still up.
- **No report exists for run 3.** Its alerts are only in the ZAP session database, which I copied (9.4 GB, not committed) to
  `~/calm-zap-session-diskfull-2026-12-09/session/` on RawArch. It might open in ZAP 2.17.1 (File → Open Session) and produce a
  report, but it was written while the disk was full, so it may be inconsistent. Everything else in `/out` is here (zap.log and plan.yaml with
  the session token removed).

### Disk growth measured

| What | Where | Growth |
|---|---|---|
| ZAP session DB (`/home/zap/.ZAP/session/untitled1.data`) | container writable layer on `/` | 9.8 GB in 35 min of active scan (03:09–03:44), ~0.28 GB/min on average, and much faster during 40016, which records every source/sink pair |
| ZAP container writable layer in total | `/` | 10.2 GB |
| Juice Shop container log (json-file) | `/var/lib/docker/containers` on `/` | 18 MB in 35 min (~0.5 MB/min), not the cause |
| Results folders | `/home` | under 3 MB per pass (alerts.json 2.3 MB before gzip) |

Root disk: 77 GB used / 15 GB free right after the failure. After I removed our two containers it was 68 GB used / 24 GB free. The other ~9 GB
that was used at the moment of failure was most likely an HSQLDB checkpoint/backup copy of the session file, which was deleted when the write failed.
That is an inference: the Docker log and overlay sizes under `/var/lib/docker` are root-only, so I could not read them directly.

## Recommended disk safeguards for the laptop run

1. Put ZAP's home on a big filesystem: in `run_juiceshop.sh` add `-v "$PWD/zap-home/$NAME":/home/zap/.ZAP` (chmod 777, never committed) to the ZAP `docker run`.
2. Budget: a 240 min main pass could reach ~70 GB of session database at the observed rate, plus the same again during an HSQLDB checkpoint.
   **Plan for ~150 GB free** on the filesystem holding ZAP's home, or expect the run to stop early.
3. Juice Shop: `--log-opt max-size=50m --log-opt max-file=2` (its log is small, but this keeps it bounded).
4. Add a disk check to the health loop in `inner_scan.sh`: log `df -P /out` free space every 15 s. Note that a full disk has to be caught on the
   host side (an extra `df` loop in `run_juiceshop.sh` that runs `docker stop zap-juiceshop-$NAME` below ~10 GB free), because the container cannot see the host's root disk.
5. Start the driver fully detached: `setsid nohup ./run_juiceshop.sh > run.out 2>&1 < /dev/null &`. On RawArch it ran inside the
   Claude app's process session, so closing the app could have killed the script. `docker run` forwards SIGTERM to the container, so ZAP could have stopped too.
6. Keep `threadPerHost: 1` and `delayInMs: 8` on any machine. Faster hardware raises the request rate, and the crash depends on the rate.
