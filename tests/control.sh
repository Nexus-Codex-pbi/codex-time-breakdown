#!/usr/bin/env bash
# THE CONTROL. Rebuild from the current source, render the legacy cases (tests/fixtures.json x light/dark
# x narrow/wide + high contrast wide + light tiny) once per variant and diff each against tests/baselines (DOM, and PNG
# when manifest.json says the PNGs are control).
#   absent   no displayMode object (every saved report from before ABC)
#   default  displayMode.mode = "timeBreakdown" (the default, set explicitly)
#   bogus    displayMode.mode = "bogus"   (invalid persisted value must fall back to Time breakdown)
#   positive timeBreakdownStyle.barHeight = 21   (POSITIVE CONTROL: must DIFFER, proves the diff can see a
#            formatting-object change; used by tests/mutation_check.sh, never part of the default run)
# Prints "CONTROL <variant>: N/M identical" and, on the default run, "PANE timeBreakdown: N/M ..." (tests/pane_check.py:
# the Time-breakdown-mode formatting model vs main's). Exits 1 on any difference.
# Usage: bash tests/control.sh [variant ...]   (default: absent default bogus)
#        TB_PACKAGED=1 bash tests/control.sh   (same, on the js + css extracted from the built .pbiviz;
#        run tests/package_check.sh first)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TB_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
mkdir -p "$TB_OUT"
VARIANTS=("$@"); [ ${#VARIANTS[@]} -eq 0 ] && VARIANTS=(absent default bogus)
if [ -n "${TB_PACKAGED:-}" ]; then
  # TB_PACKAGED=1: render the js + css taken unchanged from the .pbiviz that tests/package_check.sh built
  # (tests/packaged_bundle.py), not the harness bundle. Run package_check.sh first; nothing is rebuilt here.
  python3 "$HERE/packaged_bundle.py" || { echo "CONTROL: packaged bundle unavailable (HARNESS ERROR)"; exit 2; }
  export TB_OUT="$TB_OUT/packaged"
  echo "CONTROL bundle: PACKAGED $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["packaged"], "js", d["jsBytes"], "css", d["cssBytes"])' "$TB_OUT/bundle/identity.json")"
else
  node "$HERE/build.cjs" > "$TB_OUT/build.log" 2>&1 || { cat "$TB_OUT/build.log"; echo "CONTROL: build failed"; exit 2; }
  echo "CONTROL bundle: harness build $(tail -1 "$TB_OUT/build.log")"
fi
echo "CONTROL source: $(git -C "$HERE/.." rev-parse --short HEAD) worktree-dirty-src=$( [ -n "$(git -C "$HERE/.." status --porcelain -- src capabilities.json style)" ] && echo yes || echo no)"
status=0
for v in "${VARIANTS[@]}"; do
  case "$v" in
    absent)   overlay='{}' ;;
    default)  overlay='{"displayMode":{"mode":"timeBreakdown"}}' ;;
    bogus)    overlay='{"displayMode":{"mode":"bogus"}}' ;;
    positive) overlay='{"timeBreakdownStyle":{"barHeight":21}}' ;;
    *) echo "unknown variant $v"; exit 2 ;;
  esac
  rm -rf "$TB_OUT/control-$v"
  python3 "$HERE/render.py" --out "$TB_OUT/control-$v" --overlay "$overlay" > "$TB_OUT/control-$v.log" 2>&1
  python3 - "$HERE/baselines" "$TB_OUT/control-$v" "$v" <<'PY' || status=1
import json, sys
from pathlib import Path
base, run, variant = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
manifest = json.loads((base / 'manifest.json').read_text())
png_control = manifest.get('pngsAreControl', False)
names = sorted(p.stem for p in (base / 'dom').glob('*.txt'))
results = {r['case']: r for r in json.loads((run / 'results.json').read_text())}
sys.path.insert(0, str(base.parent))
from copy_classes import legacy_classes   # fix round 8: the named classes (T1 numberFormat.ts 9109c824 copy; T3 author colours)
identical, different, findings, named = 0, [], [], {}
for n in names:
    a = (base / 'dom' / f'{n}.txt')
    b = (run / 'dom' / f'{n}.txt')
    ok = b.exists() and a.read_bytes() == b.read_bytes()
    if ok and png_control:
        pa, pb = base / 'png' / f'{n}.png', run / 'png' / f'{n}.png'
        ok = pb.exists() and pa.read_bytes() == pb.read_bytes()
    r = results.get(n, {})
    if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
        findings.append(n)
    if ok: identical += 1
    elif b.exists() and legacy_classes(n, a.read_text(), b.read_text()): named[n] = '+'.join(legacy_classes(n, a.read_text(), b.read_text()))
    else: different.append(n)
print(f'CONTROL {variant}: {identical}/{len(names)} identical (png compared: {png_control}; render findings: {len(findings)}); '
      f'named classes only {len(named)} {sorted(set(named.values()))}; other differences {len(different)}')
for n, c in sorted(named.items()): print('  NAMED', n, c)
for n in different: print('  DIFFERS', n)
for n in findings: print('  FINDING', n)
sys.exit(0 if not different and not findings else 1)
PY
done
# Time-breakdown-mode format pane vs main (default run only; the positive control is about rendering)
if [ "$#" -eq 0 ]; then python3 "$HERE/pane_check.py" || status=1; fi
exit $status
