#!/usr/bin/env bash
# Can the fix round 5 cases (tests/fix5_tests.py) fail? Each mutation re-introduces what a fix-round-5 item
# removed; the named cases must FAIL (an assertion, not a checker exception) while it is in place. Uses the
# shared runner tests/mutate_lib.sh: a dead anchor, a tsc or build failure, an unknown case, a checker exception,
# a traceback or a missing completion record is a HARNESS ERROR (exit 2), never a kill.
#   bash tests/fix5_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX5
MUT_RUNNER="$HERE/fix5_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; RR=src/abcRenderers.ts; A=src/abc.ts
# item 1: the explanatory state is not fitted (centred at the requested padding, as at 11bf1e3)
mutate state-unfitted $V '            const applied = this.fitAbcState(layer, pad, base, setLayerPadding);' '            const applied = pad;' K01
# item 1: the short form leaves the full message visible beside it
mutate state-full-stays-visible $V '            text.classList.toggle("tb-abc-sr", shortForm);' '            text.classList.toggle("tb-abc-sr", false);' K01
# item 1: the short form drops the full message from hover
mutate state-no-hover-text $V '                state.title = full;' '                state.title = "";' K01
# item 1: below every level the short form is not cut to whole lines (half drawn on a tiny card)
mutate state-no-whole-lines $V '        if (settled === 3) {' '        if (settled === 4) {' K01
# item 1: padding never yields for a state (only the short form is used)
mutate state-padding-never-yields $V '        if (atPad > 0 && !samePadding(base, pad)) {' '        if (false) {' K01
mutate_finish
