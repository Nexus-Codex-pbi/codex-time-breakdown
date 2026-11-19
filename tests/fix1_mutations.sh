#!/usr/bin/env bash
# Can the fix round 1 cases (tests/fix1_tests.py) fail? Each mutation is a one-line deliberate defect that
# re-introduces a reviewed finding (or one of the four mutants the review found surviving); the named
# cases must FAIL while it is in place. Every file is restored with `git checkout -- <file>` and the tree
# must be clean afterwards. Prints "MUTATION <name>: <headline> -> failed [cases] (exit N)" or a finding.
#   bash tests/fix1_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX1
MUT_RUNNER="$HERE/fix1_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; A=src/abc.ts; RR=src/abcRenderers.ts; P=src/padding.ts
# reference: readings as binary doubles again (5/363 disagreements with production in the review)
mutate ref-binary tests/abc_reference.py "return Fraction(v) if isinstance(v, int) else Fraction(repr(float(v)))" "return Fraction(v)" Q12,Q13
# F9: the outline accepts any truthy override again (the fill still requires #rrggbb)
mutate outline-unvalidated $V "outline: valid ? mix(fill," "outline: overrides[k] ? mix(fill," Q09
# F6: the Twin footer always uses the plural string ("1 items")
mutate footer-plural $RR "model.itemCount === 1
            ? host.t(\"Abc_FooterOne\"" "false
            ? host.t(\"Abc_FooterOne\"" Q06
# F7 (review mutant overflow-sum-not-excluded): an overflowing segment sum is ranked as MAX_VALUE
mutate overflow-sum-not-excluded $A "if (!Number.isFinite(value)) { excluded++; overflow++; continue; }" "if (!Number.isFinite(value)) { rows.push({ index: i, label: labels[i] == null ? \"\" : String(labels[i]), value: Number.MAX_VALUE }); continue; }" Q07
# F7: the overflow keeps the non-finite wording
mutate overflow-old-wording $V "const unreadable = excluded - overflow;" "const unreadable = excluded; overflow = 0;" Q07
# review surviving mutant no-mouseleave-hide: the tooltip is never hidden on mouseleave
mutate no-mouseleave-hide $V 'this.listenAbc(node, "mouseleave", () => this.tooltipService.hide({ isTouchEvent: false, immediately: false }));' '' Q11
# review surviving mutant no-aria-pressed: marks never expose their selected state
mutate no-aria-pressed $V 'node.setAttribute("aria-pressed", String(selected));' '' Q11
# F5: every share rounds alone again (no largest-remainder distribution of the missing tenths)
mutate lr-no-distribution $RR "for (let k = 0; missing > 0 && k < order.length; k++, missing--) units[order[k]]++;" "for (let i = 0; i < n; i++) units[i] = Math.round(raw[i]);" Q05
# F5: equal remainders go to the LATER class
mutate lr-ties-later $RR "(raw[b] - Math.floor(raw[b])) - (raw[a] - Math.floor(raw[a])) || a - b);" "(raw[b] - Math.floor(raw[b])) - (raw[a] - Math.floor(raw[a])) || b - a);" Q05
# palette decision: the class ramp is the accent (Segment 1 cyan in dark mode) again
mutate accent-ramp $V "const fill = valid ? overrides[k] : mix(surface, pole, tiers[k]);" "const fill = valid ? overrides[k] : mix(surface, accent, tiers[k]);" Q14
# F10: Split bar segments are tab stops again (9 for 3 classes)
mutate split-segments-focusable $RR "const segStops = shed >= 2 && itemsBar;" "const segStops = true;" Q10
# F8: the empty state ignores the bottom side again
mutate empty-no-bottom $V "const boxH = h - dy - pad.bottom;" "const boxH = h - dy;" Q08
# review surviving mutant empty-no-hcentre: the message is not moved between the sides
mutate empty-no-hcentre $V '`translate(${(pad.left - pad.right) / 2},${dy})`);' '`translate(0,${dy})`);' Q08
# F1: the strokes are not measured (no side is held at them): content may sit under a stroke again
mutate stroke-floor-off $V "const out: Insets = { top: 0, right: 0, bottom: 0, left: 0 };" "const out: Insets = { top: 0, right: 0, bottom: 0, left: 0 }; if (out) return out;" Q01
# F1: the title may rise under the top stroke again
mutate title-under-stroke $V "return Math.max(wanted, Math.ceil(strokeTop - top));" "return wanted;" Q01
# F2: no chrome is shed; the body scrolls instead
# (fix round 4: both ladders, the chrome levels and the height levels, are held at 0)
mutate no-shed $V "const chromeShed = ABC_CHROME_SHED[style] ?? 0;
            const maxShed = ABC_MAX_SHED[style] ?? 0;" "const chromeShed = 0;
            const maxShed = 0;" Q02
# F3: the requested padding is always applied in full
mutate no-pad-yield $V "if (keeps(atPad)) {" "if (atPad || true) {" Q03
# F4: the rows no longer start after the measured Y title
mutate ytitle-margin $V "margin.left = Math.min(width / 2, Math.max(margin.left, Math.ceil(baseline + descent + 2)));" "" Q04
# F4: the Y title baseline is today's again (glyphs off the card at large fonts)
mutate ytitle-baseline $V ".attr(\"y\", this.yTitleBaseline ?? 12 + Math.max(0, -this.legacyPadDx))" ".attr(\"y\", 12 + Math.max(0, -this.legacyPadDx))" Q04
mutate_finish
