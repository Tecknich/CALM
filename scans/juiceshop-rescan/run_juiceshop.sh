#!/bin/bash
# Run on the Docker host, from this folder. Two passes, each against a fresh Juice Shop container:
#   main     scanner.injectable=27 (query, POST, headers, cookies): same settings as the 2026-12-08 scans
#   urlpath  scanner.injectable=31 (adds URL path segments): supplement, kept separate
# Results land in results/<pass>/.
set -u
cd "$(dirname "$0")"
ZAP=zaproxy/zap-stable:2.17.1; JS=bkimminich/juice-shop:latest
docker network inspect calm-net >/dev/null 2>&1 || docker network create calm-net
docker pull $JS; docker pull $ZAP
for PASS in main:27 urlpath:31; do
  NAME=${PASS%%:*}; INJ=${PASS##*:}; OUT=$PWD/results/$NAME
  [ -f "$OUT/done.json" ] && continue
  mkdir -p "$OUT"; chmod 777 "$OUT"
  docker rm -f calm-juiceshop >/dev/null 2>&1
  docker run -d --name calm-juiceshop --network calm-net --network-alias juiceshop --restart unless-stopped $JS
  docker run --rm --name zap-juiceshop-$NAME --network calm-net \
    -v "$PWD":/plans:ro -v "$OUT":/out --entrypoint bash $ZAP /plans/inner_scan.sh $INJ
  docker inspect calm-juiceshop --format '{"image":"{{.Image}}","restart_count":{{.RestartCount}},"started_at":"{{.State.StartedAt}}","status":"{{.State.Status}}"}' > "$OUT/target.json"
  docker logs --tail 200 calm-juiceshop > "$OUT/juiceshop-tail.log" 2>&1
  echo "$(date -u +%FT%TZ) pass $NAME finished"
done
docker rm -f calm-juiceshop >/dev/null 2>&1
