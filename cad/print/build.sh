#!/usr/bin/env bash
# Slice the print plates of print.json for the Bambu X1C (0.4 mm, textured PEI).
#   cad/print/build.sh [plate ...]     (default: every plate that is not blocked)
# Input: cad/out/*.stl (run cad/build.sh first after a model change).
# Output in cad/print/out/ (gitignored):
#   <plate>.gcode.3mf  G-code only, ready to print
#   <plate>.3mf        editable Bambu Studio project, same slice
# BAMBU overrides the Bambu Studio AppImage. A blocked plate is refused.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cad="$(dirname "$here")"
BAMBU=${BAMBU:-$(ls "$HOME"/bin/BambuStudio*.AppImage | sort | tail -n1)}
cfg() { python3 -I -c 'import json,sys; P=json.load(open(sys.argv[1]))["plates"]; '"$1" "$here/print.json" "${@:2}"; }
if [ $# -eq 0 ]; then
  mapfile -t plates < <(cfg 'print("\n".join(n for n in P if "blocked" not in P[n]))')
else plates=("$@"); fi
mkdir -p "$here/out"
for plate in "${plates[@]}"; do
  echo "== $plate"
  why=$(cfg 'print(P[sys.argv[2]].get("blocked",""))' "$plate")
  if [ -n "$why" ]; then echo "  BLOCKED: $why (remove \"blocked\" in print.json)"; exit 1; fi
  work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
  python3 -I "$here/make_plate.py" "$cad" "$plate" "$work/in.3mf"
  # Sliced twice: only a slicing run with --min-save writes the G-code-only
  # package. The CLI writes result.json to its working directory.
  slice() { "$BAMBU" --slice 0 --arrange 0 --orient 0 --outputdir "$work" "$@" "$work/in.3mf" >>cli.log 2>&1; }
  (cd "$work" && slice --export-3mf full.3mf && slice --min-save --export-3mf gcode.3mf) \
    || { tail -n 20 "$work/cli.log"; exit 1; }
  python3 -I - "$work/result.json" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1]))
if r.get("return_code") != 0:
    sys.exit("  slicing failed: %s" % r.get("error_string"))
p = r["sliced_plates"][0]
t = int(p["total_predication"])
print("  %dh%02dm, %.1f g%s" % (t // 3600, t % 3600 // 60, sum(f["total_used_g"] for f in p["filaments"]),
      ("  WARNING: " + p["warning_message"]) if p.get("warning_message") else ""))
EOF
  mv "$work/full.3mf" "$here/out/$plate.3mf"
  mv "$work/gcode.3mf" "$here/out/$plate.gcode.3mf"
  rm -rf "$work"
  echo "  -> $here/out/$plate{.gcode,}.3mf"
done
