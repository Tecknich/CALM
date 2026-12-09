#!/bin/bash
# Runs INSIDE a zaproxy/zap-stable container. Usage: inner_scan.sh <injectable-bitmask>
set -u
INJ=${1:-27}; B=http://juiceshop:3000; mkdir -p /out
for i in $(seq 1 90); do curl -sf -o /dev/null $B/rest/admin/application-version && break; sleep 2; done
curl -s $B/rest/admin/application-version > /out/app-version.json
REG='{"email":"calm@example.com","password":"CalmScan#2026","passwordRepeat":"CalmScan#2026","securityQuestion":{"id":1,"question":"Your eldest siblings middle name?"},"securityAnswer":"calm"}'
curl -s -H 'Content-Type: application/json' -d "$REG" $B/api/Users -o /out/register.json
LOGIN=$(curl -s -H 'Content-Type: application/json' -d '{"email":"calm@example.com","password":"CalmScan#2026"}' $B/rest/user/login)
T=$(echo "$LOGIN" | python3 -c 'import sys,json;print(json.load(sys.stdin)["authentication"]["token"])')
BID=$(echo "$LOGIN" | python3 -c 'import sys,json;print(json.load(sys.stdin)["authentication"]["bid"])')
USERID=$(curl -s -H "Authorization: Bearer $T" $B/rest/user/whoami | python3 -c 'import sys,json;print(json.load(sys.stdin)["user"]["id"])')
if [ -z "$T" ]; then echo '{"error":"login failed"}' > /out/done.json; exit 1; fi
sed -e "s|@@AUTH@@|Bearer $T|" -e "s|@@TOKEN@@|$T|" -e "s|@@BID@@|$BID|g" -e "s|@@UID@@|$USERID|g" /plans/juiceshop-rescan.yaml > /out/plan.yaml
echo "{\"scan\":\"juiceshop-rescan\",\"injectable\":$INJ,\"started_utc\":\"$(date -u +%FT%TZ)\"}" > /out/run.json
# Health log: one line every 15 s, so a target outage during the active scan is visible afterwards.
( while true; do echo "$(date -u +%FT%TZ) $(curl -s -m 5 -o /dev/null -w '%{http_code}' $B/rest/admin/application-version)" >> /out/health.log; sleep 15; done ) &
HP=$!
/zap/zap.sh -cmd -silent -Xmx2048m -config scanner.injectable=$INJ -config scanner.scanHeadersAllRequests=false \
  -autorun /out/plan.yaml > /out/zap.log 2>&1
RC=$?; kill $HP
# Session values are removed from the saved plan and log.
sed -i -e "s|$T|[session value removed]|g" /out/plan.yaml /out/zap.log
echo "{\"scan\":\"juiceshop-rescan\",\"exit\":$RC,\"finished_utc\":\"$(date -u +%FT%TZ)\"}" > /out/done.json
