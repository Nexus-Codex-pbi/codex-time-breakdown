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
# T3: the forced mode paints its surface token over the author's Background again; the contrast swap returns for the title
mutate bg-token-again $V '            if (this.inkOverride && bgSet && !this.isHighContrast) {' '            if (false && bgSet) {' N03
mutate title-contrast-swap $V '            const adaptiveTitle = authorInk(setTitle, this.adaptiveInk("#1a1a2e"), setTitle === "#1a1a2e");' '            const adaptiveTitle = authorInk(setTitle, this.adaptiveInk("#1a1a2e"), setTitle === "#1a1a2e" || (this.inkOverride && contrastRatio(setTitle, this.surfaceHex) < 4.5));' N03
# T4: Shift no longer adds to the selection (a Time breakdown row; an ABC mark)
mutate row-shift-replaces $V '                    this.selectionManager.select(identity, e.ctrlKey || e.metaKey || e.shiftKey).then(() => this.applySelection());' '                    this.selectionManager.select(identity, e.ctrlKey || e.metaKey).then(() => this.applySelection());' N04
mutate mark-shift-replaces $V $'            // Fix round 8 (T4): Ctrl, Cmd or Shift adds to the selection, as in Power BI\'s own visuals\n            select(e.ctrlKey || e.metaKey || e.shiftKey);' $'            select(e.ctrlKey || e.metaKey);' N04
# T5: the title-rung cut guard is gone (fix round 7 F2: a yielded title that cuts more names must not win)
mutate title-rung-cut-guard $V '            if (without <= withTitle || !yielded || this.abcCutTexts(yielded) > cutWith) this.renderAbc(options, dv, theme, hc, "keep");' '            if (without <= withTitle || !yielded) this.renderAbc(options, dv, theme, hc, "keep");' N05
# desk4 (VW/AT Desktop restore class): a selected id matched by its getKey() text again (a bookmark restore dims everything)
mutate restore-by-key $V '                on = !!id && selected.some(s => id.equals(s));' '                on = !!id && selected.some(s => id.getKey() === s.getKey());' N07
# desk10b: the rows fold behind an "N more" line again (the last kept row is the last row drawn; the rest are removed)
mutate fold-back $V '            yOffset += rowH + Math.max(4, rowSpacing);' '            yOffset += rowH + Math.max(4, rowSpacing); if (rowIndex > 0 && rowIndex === data.rows.length - 1) { rowG.remove(); this.container.append("text").classed("tb-rows-more", true).text("1 more"); }' S01
# desk13: the layout ignores the vertical scrollbar's width again (legend under the bar, sideways scroll)
mutate bar-width-ignored $V '                if (bar > 0 && bar < w) {' '                if (false && bar > 0 && bar < w) {' S02
mutate_finish
