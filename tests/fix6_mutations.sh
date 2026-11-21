#!/usr/bin/env bash
# Can the fix round 6 cases (tests/fix6_tests.py) fail? Each mutation re-introduces what a fix-round-6 item removed,
# or (L03, L04) re-applies the review-6 survivor that the old suites could not catch; the named cases must FAIL (an
# assertion, not a checker exception) while it is in place. Finding 1's mutant ("0.0%" again) is in fix5_mutations.sh
# beside the other tiny-share mutants (K02). Shared runner tests/mutate_lib.sh: a dead anchor, a tsc or build
# failure, an unknown case, a checker exception, a traceback or a missing completion record is a HARNESS ERROR.
#   bash tests/fix6_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX6
MUT_RUNNER="$HERE/fix6_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
# L01 stops at its first bad render under a mutant (fix6_tests.py FAILFAST); a full L01 is 2016 renders
export TB_FAILFAST=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; RR=src/abcRenderers.ts; A=src/abc.ts
# F2: the width is never read (32c6575: a too-wide Rows body cut its Share figures at the right edge)
mutate width-ignored $V '            if (body.scrollWidth > body.clientWidth) {' '            if (false) {' L01
# F2 (Split/Twin): a body wider than its box is not refitted for Split and Twin (their labels cut at ~100-120 px wide)
mutate split-twin-width-ignored $V '                if (style !== "rows" && shed < maxShed) return fit(applied, "full", shed + 1);' '' L01
# F2: the level without tracks is the last width level (no figureless level: 120x80 at padding 32 still cuts)
mutate no-figureless-level $V '                if (style === "rows" && shed < ABC_ROWS_FIGURELESS) return fit(applied, "full", shed < ABC_ROWS_BARE ? ABC_ROWS_BARE : ABC_ROWS_FIGURELESS);' '                if (style === "rows" && shed < ABC_ROWS_BARE) return fit(applied, "full", ABC_ROWS_BARE);' L01
# F2: the floor is dropped by the ladder (every ladder starts from the tracks again)
mutate floor-dropped $V '                shed = floor;' '                shed = 0;' L01
# F2: the figureless level keeps its Share figures
mutate figureless-keeps-share $RR '        if (figureless) shareEl.remove();' '' L01
# F3: a non-zero multiple under 0.005 reads 0.00× again
# (fix round 8 T2: re-anchored on the multiple printed through numberText.multipleText)
mutate multiple-reads-zero $RR '    if ((r > 0 || positive) && text === multipleText(0, 2)) return `<${multipleText(0.01, 2)}`;' '' L02
# F4a (review 6 survivor R6-state-fits-ignores-layer-overflow): the state fit ignores the layer's overflow
mutate state-fits-ignores-layer $V '            if (layer.scrollHeight > layer.clientHeight) return false;' '' L03
# F4b (review 6 survivor R6-negseg-small-missed): a negative segment above -0.5 is not seen
mutate negseg-small-missed $A "        readings.forEach((r, k) => { if (r !== null && r < 0) { rowNegative = true; negativeSeen[k] = true; } });" "        readings.forEach((r, k) => { if (r !== null && r < -0.5) { rowNegative = true; negativeSeen[k] = true; } });" L04
# fix round 7: the whole-line viewport may be cut below its own padding again (Twin 140x80 with a title stops scrolling)
mutate snap-below-padding $V '        for (let h = Math.floor(full); h >= Math.max(1, Math.ceil(inset)); h--) {' '        for (let h = Math.floor(full); h >= 1; h--) {' L01
mutate_finish
