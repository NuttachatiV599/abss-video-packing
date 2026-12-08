#!/usr/bin/env bash
# Build production web/ — strip the fake-backend fetch wrapper from admin.html.
# Run from repo root: ./scripts/build_production_web.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
SRC_DEMO="$ROOT/../demo_web/dist"
OUT="$ROOT/web"

mkdir -p "$OUT"
cp "$SRC_DEMO/admin.html" "$OUT/admin.html"
cp "$SRC_DEMO/client.html" "$OUT/client.html"
cp "$SRC_DEMO/license-gen.html" "$OUT/license-gen.html"
cp "$SRC_DEMO/theme.css" "$OUT/theme.css"
cp "$SRC_DEMO/index.html" "$OUT/index.html"

# Remove the fake-backend include + its fallback wrapper so /api/* hits real FastAPI.
#   1. Delete <script src="vp-backend.js">
#   2. Replace the fetch wrapper so missing VP falls through to real fetch
python3 - <<'PY'
import re, pathlib
for name in ("admin.html", "client.html"):
    p = pathlib.Path(f"../web/{name}")
    if not p.exists():
        continue
    t = p.read_text()
    # Remove vp-backend.js script tag
    t = re.sub(r'<script src="vp-backend\.js"></script>\s*', '', t)
    # Replace the wrapper that returns 500 if VP missing — make it fall through to real fetch
    t = t.replace(
        "console.error('VP backend not available');return Promise.resolve(new Response(JSON.stringify({detail:'ไม่สามารถเชื่อมต่อ backend ได้ (VP missing)'}),{status:500,headers:{'content-type':'application/json'}}))",
        "/* no fake backend — call real server */"
    )
    p.write_text(t)
    print("Patched", p.name)
PY

echo "Built production web → $OUT"
ls -la "$OUT"
