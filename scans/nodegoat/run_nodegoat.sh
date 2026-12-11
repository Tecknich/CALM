#!/bin/bash
# Run on a Docker host from this folder:  setsid nohup ./run_nodegoat.sh /path/to/NodeGoat > run.out 2>&1 < /dev/null &
# The NodeGoat checkout needs its production node_modules (npm install --omit=dev --ignore-scripts).
# Results land in results/; ZAP's home goes to zap-home/ in this folder.
set -u
NG=${1:?path to a NodeGoat checkout}; cd "$(dirname "$0")"
ZAP=zaproxy/zap-stable:2.17.1; OUT=$PWD/results; ZH=$PWD/zap-home
mkdir -p "$OUT" "$ZH"; chmod 777 "$OUT" "$ZH"
docker network inspect calm-net >/dev/null 2>&1 || docker network create calm-net
docker rm -f calm-nodegoat calm-nodegoat-mongo >/dev/null 2>&1
docker run -d --name calm-nodegoat-mongo --network calm-net --network-alias mongo --user mongodb mongo:4.4
docker run -d --name calm-nodegoat --network calm-net --network-alias nodegoat --restart unless-stopped -v "$NG":/app:ro -w /app \
  -e MONGODB_URI=mongodb://mongo:27017/nodegoat --log-opt max-size=50m node:12-alpine \
  sh -c "until nc -z -w 2 mongo 27017 && node artifacts/db-reset.js && node server.js; do sleep 2; done"
docker run --rm --name zap-nodegoat --network calm-net --log-opt max-size=50m \
  -v "$PWD":/plans:ro -v "$OUT":/out -v "$ZH":/home/zap/.ZAP --entrypoint bash $ZAP /plans/inner_scan.sh
docker inspect calm-nodegoat --format '{"image":"{{.Image}}","restart_count":{{.RestartCount}},"started_at":"{{.State.StartedAt}}","status":"{{.State.Status}}"}' > "$OUT/target.json"
docker logs --tail 300 calm-nodegoat > "$OUT/nodegoat-tail.log" 2>&1
git -C "$NG" rev-parse HEAD > "$OUT/nodegoat-commit.txt" 2>/dev/null
echo "$(date -u +%FT%TZ) finished"
