#!/usr/bin/env bash
# Proves the mutation runner's classification (fix round 4, item 2) with one injected example per path,
# the way tests/style_mutation.sh proves its harness-error path: every example below must be classified
# exactly as stated, through the same tests/mutate_lib.sh the five mutation suites source.
#   dead-anchor      anchor not in the file                          -> HARNESS ERROR (dead anchor)
#   type-error       valid JavaScript, a TypeScript type error       -> HARNESS ERROR (tsc --noEmit), although
#                                                                       tests/build.cjs would emit it
#   build-failure    a stylesheet import that does not resolve       -> HARNESS ERROR (build exit non-zero)
#   checker-raises   the named case's checker raises                 -> HARNESS ERROR (checker exception)
#   unknown-case     a named case that does not exist                -> HARNESS ERROR (no PASS/FAIL line)
#   real-defect      fix2 blank-before-negative (G01 must fail)      -> CAUGHT
#   no-op            a comment added (nothing changes)               -> SURVIVED
# Prints "MUTATION_SELFTEST: N/7 classified as expected"; exit 0 only on 7/7.
#   bash tests/mutation_selftest.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=SELFTEST
MUT_RUNNER="$HERE/fix2_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
A=src/abc.ts
ok=0
expect() {  # want-prefix name file anchor replacement cases
  local want="$1"; shift
  local line; line=$(mutate "$@" | tail -1)
  echo "$line"
  if [[ "$line" == "MUTATION $1: $want"* ]]; then ok=$((ok + 1)); echo "SELFTEST $1: as expected ($want)"; else echo "SELFTEST $1: WRONG (wanted $want)"; fi
}
expect "HARNESS ERROR: dead anchor" dead-anchor $A 'this anchor is not in the source' 'x' G01
expect "HARNESS ERROR: tsc --noEmit failed" type-error $A 'const limit = Math.max(0, Math.floor(rowLimit));' 'const limit: string = Math.max(0, Math.floor(rowLimit)) as unknown as string;' G01
expect "HARNESS ERROR: build exit non-zero" build-failure style/visual.less '.tb-abc-layer {' '@import "./no-such-stylesheet.less";
.tb-abc-layer {' G01
expect "HARNESS ERROR: G01: checker exception" checker-raises tests/fix2_tests.py 'def g01(rig):
' 'def g01(rig):
    raise RuntimeError("injected checker exception")
' G01
expect "HARNESS ERROR: G99: no PASS/FAIL line" unknown-case $A 'const limit = Math.max(0, Math.floor(rowLimit));' 'const limit = Math.max(0, Math.floor(rowLimit)); // unknown-case' G99
expect "CAUGHT" real-defect $A "        if (rowNegative) { negative++; continue; }" "        if (readings.some(r => r === null)) { excluded++; continue; } if (rowNegative) { negative++; continue; }" G01
expect "SURVIVED" no-op $A 'const limit = Math.max(0, Math.floor(rowLimit));' 'const limit = Math.max(0, Math.floor(rowLimit)); // no-op' G01
$MUT_BUILD > /dev/null 2>&1
# shellcheck disable=SC2086
[ -z "$(git status --porcelain --untracked-files=no -- $MUT_CLEAN)" ] && echo "tree clean after selftest" || { echo "TREE DIRTY"; exit 2; }
echo "MUTATION_SELFTEST: $ok/7 classified as expected"
[ "$ok" -eq 7 ] && exit 0 || exit 1
