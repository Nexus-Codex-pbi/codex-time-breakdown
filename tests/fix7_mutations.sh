#!/usr/bin/env bash
# Can the fix round 7 cases (tests/fix7_tests.py) fail? Each mutation re-introduces what a fix-round-7 item removed
# (review 7, docs/research/2026-11-20-codex-review7-time-breakdown-abc.md); the named cases must FAIL (an assertion,
# not a checker exception) while it is in place. Shared runner tests/mutate_lib.sh: a dead anchor, a tsc or build
# failure, an unknown case, a checker exception, a traceback or a missing completion record is a HARNESS ERROR.
# The two step-0 mutants patch src/shared/numberFormat.ts for the length of one mutant only (restored after each, as
# every mutant is); nothing under src/shared is edited by this round beyond the step-0 copy.
#   bash tests/fix7_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX7
MUT_RUNNER="$HERE/fix7_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
# M02 and M06 stop at their first failing configuration under a mutant (fix7_tests.py FAILFAST)
export TB_FAILFAST=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; RR=src/abcRenderers.ts; A=src/abc.ts; NF=src/shared/numberFormat.ts
# F1 (step 0): a quoted percent sign is an active percent again (0.0"%" reads 123.0% for 1.23)
# (fix round 8: re-anchored on the 9109c824 copy, whose pattern scan skips quoted symbols with `if (symbols[i].lit) continue;`)
mutate quoted-percent-active $NF $'        if (symbols[i].lit) continue;\n        const c = symbols[i].c;\n        if (c === ".") {' $'        const c = symbols[i].c;\n        if (c === ".") {' M01
# F1 (step 0): a huge finite percentage overflows to infinity again
# (fix round 8: re-anchored on the 9109c824 copy, where a scaled product past the double range shifts the digits)
mutate huge-percent-infinity $NF $'    if (!isFinite(scaled)) {\n        text = shiftedDigits(value, scale, precision);' $'    if (false) {\n        text = shiftedDigits(value, scale, precision);' M01
# F2: no readings-based choice (164x185 folds the three named rows again). `shed < 0` never holds; a bare `if (false)`
# fails tsc (the block reads model.rows, which the condition's style test narrows)
mutate readings-choice-gone $V '            if (alternative && style === "rows" && shed < ABC_ROWS_FIGURELESS && limit < Math.min(settings.rowLimit, model.rows.length)) {' '            if (alternative && style === "rows" && shed < 0 && limit < Math.min(settings.rowLimit, model.rows.length)) {' M02
# F2: the title rung takes rows again (138 -> 140 px at 100 px tall folds the last named row)
mutate title-rung-takes-rows $V '        if (title === "auto" && showTitle && style === "rows" && readings() < Math.min(settings.rowLimit, model.rows.length)) {' '        if (false) {' M02
# F3: a bound "<0.1%" no longer takes a tenth from the figures beside it (80.0%, 20.0%, <0.1%)
mutate bound-budget-1000 $RR '        const budget = bound.some(b => b) ? 999 : 1000;' '        const budget = 1000;' M03
# F4: the positive flag is not carried into the shares (an underflowed share reads 0% / an unqualified 100%)
mutate positive-flag-dropped $RR '    const pos = clean.map((s, i) => s > 0 || !!(positive && positive[i]));' '    const pos = clean.map(s => s > 0);' M04
# F4: classification marks nothing positive
mutate classify-positive-false $A '            positive: ranked[i].value > 0,' '            positive: false,' M04
# F5: a positive amount the format rounds to zero prints the zero again
mutate amount-zero-again $V '        if (!(value > 0) || !Number.isFinite(value) || /[1-9]/.test(text)) return text;' '        return text;' M05
# F5: the first non-zero decimal may be a round-up (0.0006 reads 0.001)
mutate amount-round-up $V '            return /[1-9][^0-9]*$/.test(finer) ? finer : widened;' '            return widened;' M05
# F6: no figureless Twin level (90x60 half-draws a percentage)
mutate twin-figureless-gone $V '                if (style === "twin" && shed < ABC_TWIN_FIGURELESS) return fit(applied, "full", ABC_TWIN_FIGURELESS);' '' M06
# F7: the outer frame scrolls in ABC mode again (the 56 px corner signature gives a 42 px card two gutters)
mutate outer-frame-scrolls $V '        this.scrollContainer.style("width", w + "px").style("height", h + "px").style("overflow", "hidden");' '        this.scrollContainer.style("width", w + "px").style("height", h + "px");' M07
# F7: the title never yields to the message
mutate title-never-yields $V '            if (showTitle && fitted.lost) {' '            if (false) {' M07
# F8: the detail viewport is not cut to whole lines
mutate viewport-not-snapped $V '        if (state.over) this.snapAbcViewport(body);' '' M08
mutate_finish
