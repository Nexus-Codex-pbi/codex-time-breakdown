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
# item 5: the overall amount summed naively again ([1e16] + eleven 1s reads 1e16)
mutate total-naive $A '    const rawTotal = rawAmount(ranked.map(r => r.value));' '    const rawTotal = ranked.reduce((a, r) => a + r.value, 0);' K05
# item 5: class amounts summed naively again
mutate class-amount-naive $A '        const rawSum = rawAmount(members.map(m => m.value));' '        const rawSum = members.reduce((a, m) => a + m.value, 0);' K05
# item 5: fold amounts summed naively again
mutate fold-amount-naive $A 'valueSum: rawAmount(members.map(m => m.value)), share,' 'valueSum: members.reduce((a, m) => a + m.value, 0), share,' K05
# item 5: an amount past the number range reads Infinity instead of too large
mutate amount-overflow-infinity $A '    return Number.isFinite(total) ? total : null;' '    return total;' K05
mutate_finish
