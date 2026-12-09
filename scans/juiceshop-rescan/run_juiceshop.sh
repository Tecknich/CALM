#!/bin/bash
# Run on the Docker host, from this folder, fully detached so closing an app cannot kill it:
#   setsid nohup ./run_juiceshop.sh > run.out 2>&1 < /dev/null &
# Passes, each against a fresh Juice Shop container (default: main only; pass names as arguments for others):
#   main     scanner.injectable=27 (query, POST, headers, cookies): same settings as the 2026-12-08 scans
#   urlpath  scanner.injectable=31 (adds URL path segments): supplement, kept separate
# Results land in results/<pass>/. ZAP's home (session database, can reach tens of GB) goes to zap-home/<pass>/ in
# this folder, so put this folder on a disk with room. A watchdog stops ZAP if that disk drops below MIN_FREE_GB.
set -u
cd "$(dirname "$0")"
ZAP=zaproxy/zap-stable:2.17.1; JS=bkimminich/juice-shop:latest; MIN_FREE_GB=${MIN_FREE_GB:-20}
docker network inspect calm-net >/dev/null 2>&1 || docker network create calm-net
docker pull $JS; docker pull $ZAP
for NAME in ${@:-main}; do
  case $NAME in main) INJ=27 ;; urlpath) INJ=31 ;; *) echo "unknown pass $NAME"; continue ;; esac
  OUT=$PWD/results/$NAME; ZH=$PWD/zap-home/$NAME
  [ -f "$OUT/done.json" ] && continue
  mkdir -p "$OUT" "$ZH"; chmod 777 "$OUT" "$ZH"
  docker rm -f calm-juiceshop >/dev/null 2>&1
  docker run -d --name calm-juiceshop --network calm-net --network-alias juiceshop --restart unless-stopped \
    --log-opt max-size=50m --log-opt max-file=2 $JS
  ( while sleep 30; do
      FREE=$(df -P -BG "$ZH" | awk 'NR==2{gsub("G","",$4);print $4}'); ROOT=$(df -P -BG / | awk 'NR==2{gsub("G","",$4);print $4}')
      echo "$(date -u +%FT%TZ) free_gb=$FREE root_free_gb=$ROOT zap_home=$(du -sm "$ZH" 2>/dev/null | cut -f1)MB" >> "$OUT/disk.log"
      if [ "$FREE" -lt "$MIN_FREE_GB" ] || [ "$ROOT" -lt 5 ]; then echo "$(date -u +%FT%TZ) LOW DISK: stopping ZAP" >> "$OUT/disk.log"; docker stop zap-juiceshop-$NAME; break; fi
    done ) &
  WD=$!
  docker run --rm --name zap-juiceshop-$NAME --network calm-net --log-opt max-size=50m \
    -v "$PWD":/plans:ro -v "$OUT":/out -v "$ZH":/home/zap/.ZAP --entrypoint bash $ZAP /plans/inner_scan.sh $INJ
  kill $WD 2>/dev/null
  docker inspect calm-juiceshop --format '{"image":"{{.Image}}","restart_count":{{.RestartCount}},"started_at":"{{.State.StartedAt}}","status":"{{.State.Status}}"}' > "$OUT/target.json"
  docker logs --tail 200 calm-juiceshop > "$OUT/juiceshop-tail.log" 2>&1
  echo "$(date -u +%FT%TZ) pass $NAME finished"
done
docker rm -f calm-juiceshop >/dev/null 2>&1
