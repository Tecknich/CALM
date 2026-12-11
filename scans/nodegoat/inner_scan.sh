#!/bin/bash
# Runs INSIDE a zaproxy/zap-stable container. Signs in as user1, fills in the plan, logs target health and whether
# the session is still signed in every 15 s, runs ZAP, then removes the session value from the saved files.
set -u
B=http://nodegoat:4000; mkdir -p /out
for i in $(seq 1 90); do curl -sf -o /dev/null $B/login && break; sleep 2; done
curl -s -c /tmp/jar -o /dev/null -d 'userName=user1&password=User1_123' $B/login
SID=$(awk '$6=="connect.sid"{print $7}' /tmp/jar)
if [ -z "$SID" ]; then echo '{"error":"login failed"}' > /out/done.json; exit 1; fi
sed -e "s|@@COOKIE@@|connect.sid=$SID|" /plans/nodegoat.yaml > /out/plan.yaml
echo "{\"scan\":\"nodegoat\",\"started_utc\":\"$(date -u +%FT%TZ)\"}" > /out/run.json
( while true; do echo "$(date -u +%FT%TZ) app=$(curl -s -m 5 -o /dev/null -w '%{http_code}' $B/login) signed_in=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -H "Cookie: connect.sid=$SID" $B/profile)" >> /out/health.log; sleep 15; done ) &
HP=$!
/zap/zap.sh -cmd -silent -Xmx2048m -config scanner.injectable=27 -config scanner.scanHeadersAllRequests=false \
  -autorun /out/plan.yaml > /out/zap.log 2>&1
RC=$?; kill $HP
sed -i -e "s|$SID|[session value removed]|g" /out/plan.yaml /out/zap.log
echo "{\"scan\":\"nodegoat\",\"exit\":$RC,\"finished_utc\":\"$(date -u +%FT%TZ)\"}" > /out/done.json
