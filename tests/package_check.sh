#!/usr/bin/env bash
# Package check in SCRATCH COPIES only (never `pbiviz package` in the working tree):
#   1. record the working-tree dist/ sha256 of the shipped 1.1.0.15 package
#   2. git archive HEAD -> $TB_OUT/pkg/head, git archive main -> $TB_OUT/pkg/main (node_modules symlinked)
#   3. pbiviz package in each copy; unzip the HEAD package and grep it:
#      content.css present and carrying the stylesheet's classes (fix round 3),
#      the added objects / strings named in MUST below present, harness sentinel / test files absent
#   4. print both package sizes; re-check the working-tree dist sha256 and a clean tracked tree
# Exit 1 on any failed assertion. If a run is interrupted, do not kill pbiviz: `pgrep -f pbiviz`, wait,
# then compare the dist sha256 with the value printed in step 1.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
export TB_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
cd "$REPO"
SHIPPED=$(ls dist/codexTimeBreakdownA1B2C3D4E5F647A8B9C0D1E2F3A4B5C6.1.1.0.15.pbiviz 2>/dev/null | head -1)
# Strings the HEAD package must carry (space separated; extended by later commits).
MUST="${TB_PKG_MUST:-}"
# The ref packaged as "head" (default HEAD). Mutation runs pass a dangling commit (git commit-tree) so the
# branch never moves and the tracked tree stays clean.
HEAD_REF="${TB_PKG_REF:-HEAD}"
fail=0
say() { echo "PACKAGE_CHECK $*"; }
bad() { echo "PACKAGE_CHECK FAIL $*"; fail=1; }

[ -n "$SHIPPED" ] || { bad "no dist/*.1.1.0.15.pbiviz in the working tree"; exit 1; }
BEFORE=$(sha256sum "$SHIPPED" | cut -d' ' -f1)
say "working-tree $(basename "$SHIPPED") sha256 before: $BEFORE"

PKG="$TB_OUT/pkg"
rm -rf "$PKG" && mkdir -p "$PKG"
build_copy() {  # name ref
  local dir="$PKG/$1"
  mkdir -p "$dir"
  git archive "$2" | tar -x -C "$dir"
  ln -s "$REPO/node_modules" "$dir/node_modules"
  ( cd "$dir" && pbiviz package > "$PKG/$1-package.log" 2>&1 )
  local rc=$?
  say "$1 ($2 $(git rev-parse --short "$2")): pbiviz package exit $rc"
  tail -3 "$PKG/$1-package.log" | sed "s/^/PACKAGE_CHECK   $1 log: /"
  [ $rc -eq 0 ] || bad "$1 package failed"
}
build_copy head "$HEAD_REF"
build_copy main main

HEAD_FILE=$(ls "$PKG"/head/dist/*.pbiviz 2>/dev/null | head -1)
MAIN_FILE=$(ls "$PKG"/main/dist/*.pbiviz 2>/dev/null | head -1)
if [ -n "$HEAD_FILE" ]; then
  mkdir -p "$PKG/unzipped"
  python3 - "$HEAD_FILE" "$PKG/unzipped" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for i in z.infolist():
    print('PACKAGE_CHECK   entry:', i.filename, i.file_size)
z.extractall(sys.argv[2])
PY
  RES=$(ls "$PKG"/unzipped/resources/*.pbiviz.json 2>/dev/null | head -1)
  [ -n "$RES" ] || bad "no resources/*.pbiviz.json in the package"
  # The stylesheet must SHIP (fix round 3): pbiviz 7 bundles style/visual.less into content.css only
  # when src imports it; pbiviz.json's "style" field alone ships nothing. Assert on the package, not
  # the repo: content.css non-empty, carries .tb-abc-layer and >= TB_PKG_MIN_CLASSES (default 50) of the
  # class selectors declared in the HEAD copy's style/visual.less (comments stripped).
  if [ -n "$RES" ]; then
    python3 - "$RES" "$PKG/head/style/visual.less" "${TB_PKG_MIN_CLASSES:-50}" <<'PY' || fail=1
import json, re, sys
res, less_path, need = sys.argv[1], sys.argv[2], int(sys.argv[3])
content = json.load(open(res, encoding='utf-8')).get('content', {})
css = content.get('css') or ''
print(f'PACKAGE_CHECK content keys: {sorted(content)}; content.css length: {len(css)}')
src = open(less_path, encoding='utf-8').read()
src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
src = re.sub(r'//[^\n]*', '', src)
classes = sorted(set(re.findall(r'\.([a-zA-Z_][\w-]*)', src)))
shipped = [c for c in classes if re.search(r'\.' + re.escape(c) + r'(?![\w-])', css)]
missing = [c for c in classes if c not in shipped]
print(f'PACKAGE_CHECK stylesheet class selectors in content.css: {len(shipped)}/{len(classes)} (need >= {need})')
ok = True
if not css.strip():
    print('PACKAGE_CHECK FAIL content.css missing or empty: the stylesheet does not ship'); ok = False
if '.tb-abc-layer' not in css:
    print('PACKAGE_CHECK FAIL .tb-abc-layer not in content.css'); ok = False
if len(shipped) < need:
    print(f'PACKAGE_CHECK FAIL only {len(shipped)} stylesheet classes ship (first missing: {missing[:5]})'); ok = False
sys.exit(0 if ok else 1)
PY
  fi
  for must in $MUST; do
    n=$(grep -o -- "$must" "$RES" | wc -l); [ "$n" -ge 1 ] && say "present: $must ($n occurrences)" || bad "missing from package: $must"
  done
  for mustnot in TB_HARNESS_SENTINEL_9c1d abc_tests padding_tests tbSerialize fixtures.json; do
    n=$(grep -rlF -- "$mustnot" "$PKG/unzipped" | wc -l)
    [ "$n" -eq 0 ] && say "absent: $mustnot (files containing it: 0)" || bad "found in package: $mustnot ($n files)"
  done
  HEAD_BYTES=$(stat -c %s "$HEAD_FILE")
else
  bad "no HEAD package to inspect"; HEAD_BYTES=0
fi
MAIN_BYTES=$( [ -n "$MAIN_FILE" ] && stat -c %s "$MAIN_FILE" || echo 0)
say "package bytes: HEAD=$HEAD_BYTES main=$MAIN_BYTES difference=$((HEAD_BYTES - MAIN_BYTES))"
[ "$MAIN_BYTES" -gt 0 ] || bad "main scratch copy produced no package"

AFTER=$(sha256sum "$SHIPPED" | cut -d' ' -f1)
say "working-tree $(basename "$SHIPPED") sha256 after:  $AFTER"
[ "$AFTER" = "$BEFORE" ] || bad "working-tree dist changed"
[ -z "$(git status --porcelain --untracked-files=no)" ] && say "git tracked files clean" || { bad "git tracked files changed"; git status --short; }
rm -f "$PKG/head/node_modules" "$PKG/main/node_modules"
[ $fail -eq 0 ] && say "ALL OK" || say "FAILED"
exit $fail
