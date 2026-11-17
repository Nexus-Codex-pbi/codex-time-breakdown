#!/usr/bin/env bash
# STYLESHEET MUTANT (fix round 3, item 6): src/visual.ts without `import "./../style/visual.less"`.
# The mutant is a dangling commit (git commit-tree on a temporary index): the branch, the index and the
# working tree never change. It must be caught by
#   1. tests/package_check.sh (TB_PKG_REF=<mutant>)        exit 1, "content.css missing or empty"
#   2. tests/packaged_bundle.py                            exit 1, no content.css
#   3. tests/packaged_abc.py on the mutant's package (--allow-no-css) and harness bundle   exit 1, unstyled
# A failed pbiviz package or harness build is a HARNESS ERROR (exit 2), never "caught".
# Everything goes to $TB_OUT/style-mutant. Prints "STYLE_MUTANT: caught by N/3" and exits 0 only on 3/3.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
BASE_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
MUT="$BASE_OUT/style-mutant"
rm -rf "$MUT" && mkdir -p "$MUT"
cd "$REPO"
line='import "./../style/visual.less";'
[ "$(git show HEAD:src/visual.ts | grep -cxF "$line")" -eq 1 ] || { echo "STYLE_MUTANT HARNESS ERROR: HEAD src/visual.ts does not import the stylesheet exactly once"; exit 2; }
git show HEAD:src/visual.ts | grep -vxF "$line" > "$MUT/visual.ts"
blob=$(git hash-object -w "$MUT/visual.ts")
export GIT_INDEX_FILE="$MUT/index"
git read-tree HEAD
git update-index --cacheinfo "100644,$blob,src/visual.ts"
tree=$(git write-tree)
unset GIT_INDEX_FILE
mutant=$(git commit-tree "$tree" -p HEAD -m "style mutant: no stylesheet import")
echo "STYLE_MUTANT mutant commit $mutant (dangling; branch stays at $(git rev-parse --short HEAD))"
caught=0

TB_OUT="$MUT" TB_PKG_REF="$mutant" bash "$HERE/package_check.sh" > "$MUT/package_check.log" 2>&1; rc=$?
grep -E "head \(|content keys|class selectors|FAIL content|ALL OK|FAILED" "$MUT/package_check.log" | sed 's/^/STYLE_MUTANT   /'
grep -q "PACKAGE_CHECK head (.*pbiviz package exit 0" "$MUT/package_check.log" || { echo "STYLE_MUTANT HARNESS ERROR: mutant package did not build"; exit 2; }
if [ $rc -eq 1 ] && grep -q "content.css missing or empty" "$MUT/package_check.log"; then caught=$((caught+1)); echo "STYLE_MUTANT 1 package_check: CAUGHT (exit $rc)"; else echo "STYLE_MUTANT 1 package_check: SURVIVED (exit $rc)"; fi

TB_OUT="$MUT" python3 "$HERE/packaged_bundle.py" > "$MUT/packaged_bundle.log" 2>&1; rc=$?
sed 's/^/STYLE_MUTANT   /' "$MUT/packaged_bundle.log"
if [ $rc -eq 1 ] && grep -q "content.css missing or empty" "$MUT/packaged_bundle.log"; then caught=$((caught+1)); echo "STYLE_MUTANT 2 packaged_bundle: CAUGHT (exit $rc)"; else echo "STYLE_MUTANT 2 packaged_bundle: SURVIVED (exit $rc)"; fi

# 3: render the mutant anyway (as Power BI would load it) from its package and from its harness build
TB_OUT="$MUT" python3 "$HERE/packaged_bundle.py" --allow-no-css > /dev/null 2>&1 || { echo "STYLE_MUTANT HARNESS ERROR: packaged bundle (allow-no-css)"; exit 2; }
src="$MUT/pkg/head"
ln -sfn "$REPO/node_modules" "$src/node_modules"
TB_OUT="$MUT" node "$src/tests/build.cjs" > "$MUT/build.log" 2>&1 || { tail -5 "$MUT/build.log"; echo "STYLE_MUTANT HARNESS ERROR: mutant harness build failed"; rm -f "$src/node_modules"; exit 2; }
rm -f "$src/node_modules"
sed 's/^/STYLE_MUTANT   harness build: /' "$MUT/build.log"
TB_OUT="$MUT" python3 "$HERE/packaged_abc.py" > "$MUT/packaged_abc.log" 2>&1; rc=$?
head -4 "$MUT/packaged_abc.log" | sed 's/^/STYLE_MUTANT   /'
if [ $rc -eq 2 ]; then echo "STYLE_MUTANT HARNESS ERROR: packaged_abc"; exit 2; fi
if [ $rc -eq 1 ] && grep -q "unstyled" "$MUT/packaged_abc.log"; then caught=$((caught+1)); echo "STYLE_MUTANT 3 packaged_abc: CAUGHT (exit $rc, $(grep -c 'packaged unstyled' "$MUT/packaged_abc.log") cases packaged-unstyled)"; else echo "STYLE_MUTANT 3 packaged_abc: SURVIVED (exit $rc)"; fi

echo "STYLE_MUTANT: caught by $caught/3"
[ -z "$(git status --porcelain --untracked-files=no)" ] && echo "STYLE_MUTANT git tracked files clean" || { echo "STYLE_MUTANT tracked tree changed"; exit 2; }
[ $caught -eq 3 ] && exit 0 || exit 1
