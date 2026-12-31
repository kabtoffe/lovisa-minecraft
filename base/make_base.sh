#!/bin/bash
# Regenerate the base map from current open data. The blueprints were made for the released
# .mcworld; a fresh run can differ where OpenStreetMap or the elevation data has changed.
# usage: base/make_base.sh /path/to/arnis-linux   (tested with Arnis v3.6.0)
set -euo pipefail
arnis=$(realpath "$1")
here=$(dirname "$(realpath "$0")")
out=$PWD/base-map
mkdir -p "$out"
bbox="60.437,26.214,60.467,26.275"

"$arnis" --bedrock --bbox="$bbox" --output-dir="$(mktemp -d)" --save-json-file="$out/osm.json"

url="https://paikkatiedot.ymparisto.fi/geoserver/ryhti_building/ogc/features/v1/collections/open_building/items?f=application/geo%2Bjson&limit=2000&bbox=26.214,60.437,26.275,60.467"
curl -sf "$url" -o "$out/p1.json"
curl -sf "$url&startIndex=2000" -o "$out/p2.json"   # enough for this area (about 2,500 buildings)
jq -s '{features: (map(.features) | add)}' "$out/p1.json" "$out/p2.json" > "$out/ryhti.json"

python3 "$here/add_floors.py" "$out/osm.json" "$out/ryhti.json" "$out/osm-floors.json"
"$arnis" --bedrock --file="$out/osm-floors.json" --bbox="$bbox" --spawn-lat=60.4568 --spawn-lng=26.2258 \
         --gamemode creative --map-preview --output-dir="$out"
