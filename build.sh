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
echo "built build/calm-alpha-$VERSION.zap"
