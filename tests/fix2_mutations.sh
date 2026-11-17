#!/usr/bin/env bash
# Can the fix round 2 cases (tests/fix2_tests.py) fail? Each mutation is a one-line deliberate defect that
# re-introduces what the Codex ruling of 2026-11-17 (or brief item 5) required fixed; the named cases must
# FAIL while it is in place. Every file is restored with `git checkout -- <file>` and the tree must be clean
# afterwards. Prints "MUTATION <name>: <headline> -> failed [cases] (exit N)" or a finding.
#   bash tests/fix2_mutations.sh [name ...]
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=FIX2
MUT_RUNNER="$HERE/fix2_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts; A=src/abc.ts; RR=src/abcRenderers.ts
# G01: blank exclusion runs before negative detection again (Bad [-5, null] is excluded, Good is classed)
mutate blank-before-negative $A "        if (rowNegative) { negative++; continue; }" "        if (readings.some(r => r === null)) { excluded++; continue; } if (rowNegative) { negative++; continue; }" G01
# G01: the negative-segment state names Segment 1 whatever role carried the negative (the d85f6e1 fallback)
mutate negative-names-segment1 $V ".map(role => this.abcInputLabel(binding.inputs.find(x => x.role === role) ?? { role, name: \"\" })).join(\", \");" ".map(() => this.t(\"Abc_Role_segment1\")).join(\", \");" G01
# G02: segment sums use sequential addition again ([1e16, 1, 1] loses its two units)
mutate sequential-segment-sum $A "        const value = sum.value;" "        const value = finite.reduce((t, r) => t + r, 0);" G02
# G02: compensation kept but an overflowing sum is no longer excluded (ranked as MAX_VALUE)
mutate overflow-ranked $A "if (!Number.isFinite(value)) { excluded++; overflow++; continue; }" "if (!Number.isFinite(value)) { rows.push({ index: i, label: String(labels[i]), value: Number.MAX_VALUE }); continue; }" G02
S=stringResources/en-US/resources.resjson
# G03: the Total exclusion notice says "blank, text or not a finite number" again
mutate excluded-old-wording $S '"Abc_Notice_Excluded": "{0} categories excluded: {1} is blank, nonnumeric or nonfinite.",' '"Abc_Notice_Excluded": "{0} categories excluded (blank, text or not a finite number in {1}).",' G03
# G03: segment exclusions use the Total wording (no "at least one bound segment")
mutate segment-exclusion-as-total $V '            if (binding.source === "total") {' '            if (binding.source === "total" || true) {' G03
# G03: exclusions only in the notice, not in the tooltip / accessible context
mutate exclusions-not-in-context $V 'if (exclusions.length) context.push([this.t("Abc_Tip_Excluded"), exclusions.join(" ")]);' 'void exclusions;' G03
# G03: the normal denominator reads "All received rows" again
mutate data-all-received $S '"Abc_Data_Complete": "Eligible received categories",' '"Abc_Data_Complete": "All received rows",' G03
# G04: no "Ranked by" caption in the layer
mutate no-source-caption $V '        layer.appendChild(caption);' '        void caption;' G04
# G04: an explicit unit replaces the ranked measure in the caption
mutate unit-hides-source $V 'caption.textContent = this.t("Abc_RankedBy", source.caption);' 'caption.textContent = this.t("Abc_RankedBy", explicitUnit || source.caption);' G04
# G04: tooltips / description lose the ranking source
mutate source-not-in-context $V '            [this.t("Abc_Tip_RankedBy"), source.caption],' '' G04
# G04: every unnamed input falls back to "Segment 1" (the d85f6e1 fallback)
mutate role-fallback-segment1 $V 'role => this.t(`Abc_Role_${role}`), this.t("Abc_Source_Sum"));' '() => this.t("Abc_Role_segment1"), this.t("Abc_Source_Sum"));' G04
# G04: duplicate display names are not told apart by role
mutate duplicate-names-merged $A 'raw.filter(m => m === n).length > 1' 'raw.filter(m => m === n).length > 9' G04
# G04: a segment sum takes the first segment's format again
mutate first-segment-format $A 'const format = formats.every(f => f === formats[0]) ? formats[0] : undefined;' 'const format = formats[0];' G04
# G04 (follow-up): the caption never yields, so Twin at 300x200 with a title scrolls (F2 regression)
# (fix round 4: the caption now yields once the chrome is shed, before any data)
mutate caption-never-yields $V 'const couldFit = overflowWithoutScrollbar() <= captionHeight;
                caption.style.display = "none";' 'const couldFit = overflowWithoutScrollbar() <= captionHeight;' G04
# G04 (follow-up): the caption yields wherever the body overflows, even with room for it
mutate caption-always-yields $V '            caption.style.display = "";
            let shed = 0;' '            caption.style.display = "none";
            let shed = 0;' G04
# G05: no per-update key cache (every draw rebuilds each fold member's identity key)
mutate no-key-cache $V '                keys.set(index, key);' '                void keys;' G05
# G05: the mark keys are read from fresh identities again (d85f6e1)
mutate mark-keys-per-draw $V '        this.abcMarkKeys.set(node, mark.members.map(keyOfIndex));' '        this.abcMarkKeys.set(node, selectionOf().map(id => String((id as ISelectionId & { getKey?: () => string }).getKey?.() ?? "")));' G05
# G05: the overflow redraw runs even when it would repeat the same layout
mutate redundant-redraw $V '                if (bar !== drawnBar) over = draw(applied, shed, limit, bar);' '                over = draw(applied, shed, limit, bar);' G05
mutate_finish
