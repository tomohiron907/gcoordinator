#!/usr/bin/env bash
# Copy the browser viewer (gc.preview() without VS Code) from the gcoordinator VS Code
# extension, which holds its source: the viewer is the extension's webview.
#
#   tools/update_viewer.sh [path/to/gcoordinator-extension]
set -euo pipefail
EXT="${1:-$(dirname "$0")/../../gcoordinator-extension}"
OUT="$(dirname "$0")/../gcoordinator/viewer"
(cd "$EXT" && npm run -s build:browser)
cp "$EXT"/browser/{index.html,viewer.js,viewer.css,LICENSE.three.txt} "$OUT"/
{
  echo "Built from the gcoordinator VS Code extension (https://github.com/tomohiron907/gcoordinator-extension)"
  echo "commit $(git -C "$EXT" rev-parse --short HEAD)$(git -C "$EXT" diff --quiet HEAD -- src package.json || echo ' (with local changes)')"
  echo "by tools/update_viewer.sh. three.js: MIT License, see LICENSE.three.txt."
} > "$OUT/SOURCE.txt"
echo "updated $OUT"
