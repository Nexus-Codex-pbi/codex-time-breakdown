#!/usr/bin/env bash
# Can the fix round 8 cases (tests/fix8_tests.py) fail? Each mutation re-introduces what a fix-round-8 item removed;
# the named case must FAIL (an assertion, not a checker exception) while it is in place. Shared runner
# tests/mutate_lib.sh: a dead anchor, a tsc or build failure, an unknown case, a checker exception, a traceback or a
# missing completion record is a HARNESS ERROR.
#   bash tests/fix8_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX8
MUT_RUNNER="$HERE/fix8_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; RR=src/abcRenderers.ts
# T2: one site formats on its own again (the set of shares through toFixed, a no-format tick through toLocaleString)
mutate share-set-own-format $RR '        return shareText(u / 1000);' '        return `${(u / 10).toFixed(1)}%`;' N02
mutate tick-own-format $V '        return fixedText(value, precision);' '        return value.toLocaleString(this.host?.locale || "en-US", { minimumFractionDigits: precision, maximumFractionDigits: precision });' N02
mutate_finish
