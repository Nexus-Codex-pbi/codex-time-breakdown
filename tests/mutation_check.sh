#!/usr/bin/env bash
# Can the baseline fail? One formatting-object POSITIVE control plus one-line source mutations to legacy
# code; each must make the control (or, for the pane label, the pane check) report a NON-zero difference
# count. Each source file is restored with `git checkout -- <file>` and the tree must be clean afterwards.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
[ -z "$(git status --porcelain -- src)" ] || { echo "REFUSE: src is not clean"; exit 2; }
fail=0
count_changed() {  # $1 = control output, $2 = variant
  local same total
  same=$(echo "$1" | sed -n "s/^CONTROL $2: \([0-9]*\)\/\([0-9]*\) identical.*/\1/p")
  total=$(echo "$1" | sed -n "s/^CONTROL $2: \([0-9]*\)\/\([0-9]*\) identical.*/\2/p")
  echo $(( total - same )) "$total"
}
# P0: formatting-object positive control (timeBreakdownStyle.barHeight 20 -> 21), no source change
out=$(bash "$HERE/control.sh" positive); rc=$?
read changed total <<< "$(count_changed "$out" positive)"
echo "POSITIVE barHeight=21: $changed/$total cases changed (control exit $rc)"
[ "$changed" -gt 0 ] || { echo "POSITIVE: BASELINE CANNOT SEE A FORMATTING-OBJECT CHANGE"; fail=1; }
mutate() {  # file anchor replacement -> 0 when applied
  local f="$1" anchor="$2" replacement="$3" n
  n=$(grep -cF -- "$anchor" "$f")
  if [ "$n" != "1" ]; then echo "anchor matched $n times in $f (need exactly 1): $anchor"; return 1; fi
  python3 - "$f" "$anchor" "$replacement" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, 'w').write(s.replace(a, r))
PY
}
run_mutation() {
  local name="$1" f="$2" anchor="$3" replacement="$4"
  mutate "$f" "$anchor" "$replacement" || { echo "MUTATION $name: NOT APPLIED"; fail=1; return; }
  out=$(bash "$HERE/control.sh" absent); rc=$?
  git checkout -- "$f"
  read changed total <<< "$(count_changed "$out" absent)"
  echo "MUTATION $name: $changed/$total cases changed (control exit $rc)"
  if [ "$changed" -eq 0 ]; then echo "MUTATION $name: BASELINE CANNOT SEE THIS CHANGE"; fail=1; fi
  [ -z "$(git status --porcelain -- src)" ] || { echo "MUTATION $name: tree not clean after revert"; fail=1; }
}
run_mutation M1-geometry src/visual.ts 'const barY = categoryH + (bodyH - barHeight) / 2;' 'const barY = categoryH + (bodyH - barHeight) / 2 + 0.5;'
run_mutation M2-text src/visual.ts 'chipStr = rowIndex === 0 ? "baseline" :' 'chipStr = rowIndex === 0 ? "Baseline" :'
run_mutation M3-empty-state src/visual.ts '.text("No data");' '.text("No Data");'
# M4: a pane label. Rendering cannot see it; the pane check must.
if mutate src/settings.ts 'displayName: "Bar height",' 'displayName: "Bar Height",'; then
  node "$HERE/build.cjs" > /dev/null 2>&1
  out=$(python3 "$HERE/pane_check.py"); rc=$?
  git checkout -- src/settings.ts
  line=$(echo "$out" | grep '^PANE timeBreakdown:')
  same=$(echo "$line" | sed -n 's/^PANE timeBreakdown: \([0-9]*\)\/\([0-9]*\).*/\1/p')
  total=$(echo "$line" | sed -n 's/^PANE timeBreakdown: \([0-9]*\)\/\([0-9]*\).*/\2/p')
  echo "MUTATION M4-pane-label: $((total - same))/$total formatting models changed (pane exit $rc)"
  [ $((total - same)) -gt 0 ] || { echo "MUTATION M4-pane-label: PANE CHECK CANNOT SEE THIS CHANGE"; fail=1; }
else
  echo "MUTATION M4-pane-label: NOT APPLIED"; fail=1
fi
# leave the bundle matching the (restored) source
node "$HERE/build.cjs" >/dev/null 2>&1
[ -z "$(git status --porcelain -- src)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; fail=1; }
exit $fail
