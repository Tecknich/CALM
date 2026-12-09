#!/bin/sh
# Rebuild the CALM add-on from src/ against an installed ZAP (no Gradle needed).
# Usage: sh build.sh [ZAP_DIR]   (default /usr/share/zaproxy)
set -eu
cd "$(dirname "$0")"
ZAP_DIR=${1:-/usr/share/zaproxy}
VERSION=$(sed -n 's:.*<version>\(.*\)</version>.*:\1:p' src/main/resources/ZapAddOn.xml)
OUT=build/classes
rm -rf build && mkdir -p "$OUT"
CP="$(ls "$ZAP_DIR"/zap-*.jar | head -1):$ZAP_DIR/lib/*"
javac --release 17 -encoding UTF-8 -nowarn -cp "$CP" -d "$OUT" $(find src/main/java -name '*.java')
cp -r src/main/resources/. "$OUT"/
printf 'Manifest-Version: 1.0\n' > build/MANIFEST.MF
jar --create --file "build/calm-alpha-$VERSION.zap" --manifest build/MANIFEST.MF -C "$OUT" .
# install.py checks the package root's .zap against SHA256SUMS.json plus SHA256SUMS.local.json.
# Pin the new build in the local (gitignored) file so building never changes tracked files.
cp "build/calm-alpha-$VERSION.zap" "calm-alpha-$VERSION.zap"
python3 - "calm-alpha-$VERSION.zap" <<'PY'
import hashlib, json, sys
name = sys.argv[1]
sums = {name: hashlib.sha256(open(name, 'rb').read()).hexdigest()}
open('SHA256SUMS.local.json', 'w').write(json.dumps(sums, indent=2) + '\n')
PY
echo "built calm-alpha-$VERSION.zap (copied from build/, hash pinned in SHA256SUMS.local.json)"
