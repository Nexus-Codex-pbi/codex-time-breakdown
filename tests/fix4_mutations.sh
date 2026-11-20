#!/usr/bin/env bash
# Can the fix round 4 cases (tests/fix4_tests.py) fail? Each mutation re-introduces what a fix-round-4 item
# removed; the named cases must FAIL (an assertion, not a checker exception) while it is in place. Uses the
# shared runner tests/mutate_lib.sh: a dead anchor, a tsc or build failure, an unknown case or a checker
# exception is a HARNESS ERROR (exit 2), never a kill.
#   bash tests/fix4_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX4
MUT_RUNNER="$HERE/fix4_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; RR=src/abcRenderers.ts
# item 1: the height shed disabled (Rows keeps every author row, Twin and Split stop at their chrome levels)
ALSO_FILE=$V ALSO_ANCHOR='            while (over && shed < maxShed) over = draw(applied, ++shed, limit);
            // The caption comes back' ALSO_REPL='            // The caption comes back' \
mutate shed-disabled $V 'if (over && style === "rows") {' 'if (false) {' H01,H02
# item 1: one pixel of overflow is taken as fitting again (a classic scrollbar shows for it)
mutate overflow-tolerance $V '            return body.scrollHeight > body.clientHeight;' '            return body.scrollHeight > body.clientHeight + 1;' H01
# item 1: the "N more" folds drop once Rows lowers its rows (categories past the shown rows unreachable)
mutate folds-dropped $V 'renderClassRows(body, model, foldRows(model.rows, limit), palette, host, box)' 'renderClassRows(body, model, foldRows(model.rows, limit).filter(e => limit >= settings.rowLimit || e.kind === "item"), palette, host, box)' H01,H02
# item 3: the default outline is no longer strengthened to 3:1 against the card and the track
mutate outline-not-reached $V 'c => contrastRatio(c, surface) >= 3 && contrastRatio(c, track) >= 3),' '() => true),' H03
# item 3: the track is no longer strengthened to 1.3:1 against the card
mutate track-not-reached $V 'c => contrastRatio(c, surface) >= 1.3);' '() => true);' H03
# item 4: a class mark counts as selected only when EVERY member is (a partly selected class stays dimmed)
mutate group-select-every $V 'const selected = members.some(key => keys.has(key));' 'const selected = members.every(key => keys.has(key));' H04
# item 1: the notices never take their short form (a short card with notices scrolls again)
# fix round 5 (item 4), Codex's two survivors at 11bf1e3: a fully transparent default track; a fully transparent
# default outline (H03 read their RGB and ignored the alpha)
mutate transparent-track $V '            track,
            // Opaque' '            track: toRgba(track, 100),
            // Opaque' H03
mutate invisible-default-outline $V ': reach(mix(surface, pole, Math.min(1, tiers[k] + 0.18)), pole, c => contrastRatio(c, surface) >= 3 && contrastRatio(c, track) >= 3),' ': toRgba(reach(mix(surface, pole, Math.min(1, tiers[k] + 0.18)), pole, c => contrastRatio(c, surface) >= 3 && contrastRatio(c, track) >= 3), 100),' H03
mutate notices-never-short $V '            if (over && notices === "full" && this.compactAbcNotices()) return fit(applied, "short", floor, alternative);' '' H05
mutate_finish
