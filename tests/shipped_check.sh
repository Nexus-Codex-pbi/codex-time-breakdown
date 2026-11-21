#!/usr/bin/env bash
# CUSTOMER-TODAY CHECK (fix round 3). Every certified package 1.1.0.4-1.1.0.15 shipped with NO content.css,
# so customers have never run the 123-byte legacy rules (.time-breakdown-scroll, .time-breakdown) that this
# branch now ships. The baselines cannot show whether shipping them moves anything: they were rendered with
# the harness injecting the stylesheet. This renders the 108 legacy cases (displayMode absent) from
#   shipped  dist/*.1.1.0.15.pbiviz content.js, no css (read only)          -> $TB_OUT/packaged-shipped
#   head     $TB_OUT/pkg/head .pbiviz content.js + content.css               -> $TB_OUT/packaged
# and requires DOM and PNG bytes identical per case.
#   bash tests/package_check.sh && bash tests/shipped_check.sh
# Prints "SHIPPED legacy: N/M identical to the shipped 1.1.0.15 package (DOM + PNG)". Exit 1 on any difference.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TB_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
python3 "$HERE/packaged_bundle.py" || { echo "SHIPPED: head packaged bundle unavailable (HARNESS ERROR)"; exit 2; }
python3 "$HERE/packaged_bundle.py" --copy shipped --allow-no-css || { echo "SHIPPED: shipped bundle unavailable (HARNESS ERROR)"; exit 2; }
for side in shipped head; do
  root="$TB_OUT/packaged"; [ "$side" = shipped ] && root="$TB_OUT/packaged-shipped"
  rm -rf "$root/legacy-absent"
  TB_OUT="$root" python3 "$HERE/render.py" --out "$root/legacy-absent" --overlay '{}' > "$root/legacy-absent.log" 2>&1 \
    || { tail -5 "$root/legacy-absent.log"; echo "SHIPPED: $side render failed (HARNESS ERROR)"; exit 2; }
done
python3 - "$TB_OUT/packaged-shipped/legacy-absent" "$TB_OUT/packaged/legacy-absent" "$HERE" <<'PY'
import json, sys
from pathlib import Path
a, b = Path(sys.argv[1]), Path(sys.argv[2])
names = sorted(p.stem for p in (a / 'dom').glob('*.txt'))
sys.path.insert(0, sys.argv[3])
from copy_classes import legacy_classes   # fix round 8: the named classes (T1 numberFormat.ts 9109c824 copy; T3 author colours)
same, diff, findings, named = 0, [], [], {}
for side in (a, b):
    for r in json.loads((side / 'results.json').read_text()):
        if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
            findings.append(f"{side.parent.name}:{r['case']}")
for n in names:
    ok = (b / 'dom' / f'{n}.txt').exists() and (a / 'dom' / f'{n}.txt').read_bytes() == (b / 'dom' / f'{n}.txt').read_bytes()
    ok = ok and (b / 'png' / f'{n}.png').exists() and (a / 'png' / f'{n}.png').read_bytes() == (b / 'png' / f'{n}.png').read_bytes()
    da, db = (a / 'dom' / f'{n}.txt'), (b / 'dom' / f'{n}.txt')
    if ok: same += 1
    elif db.exists() and legacy_classes(n, da.read_text(), db.read_text()): named[n] = '+'.join(legacy_classes(n, da.read_text(), db.read_text()))
    else: diff.append(n)
print(f'SHIPPED legacy: {same}/{len(names)} identical to the shipped 1.1.0.15 package (DOM + PNG; render findings: {len(findings)}); '
      f'named classes only {len(named)} {sorted(set(named.values()))}; other differences {len(diff)}')
for n, c in sorted(named.items()): print('  NAMED', n, c)
for n in diff: print('  DIFFERS', n)
for n in findings: print('  FINDING', n)
sys.exit(0 if names and not diff and not findings else 1)
PY
