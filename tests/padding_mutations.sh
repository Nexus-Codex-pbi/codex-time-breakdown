#!/usr/bin/env bash
# Can the named Content padding cases fail? Each mutation is a one-line deliberate defect in the padding
# source; the named cases that guard it must FAIL while it is in place. Every file is restored with
# `git checkout -- <file>` and the tree must be clean afterwards. Prints
# "MUTATION <name>: <headline> -> failed [cases] (exit N)" or a finding.
#   bash tests/padding_mutations.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
MUT_LABEL=PADDING
MUT_RUNNER="$HERE/padding_tests.py"
MUT_CLEAN="src style stringResources capabilities.json tests"
MUT_STRICT=1
ONLY=" $* "
# shellcheck source=tests/mutate_lib.sh
. "$HERE/mutate_lib.sh"
V=src/visual.ts
P=src/padding.ts
S=src/settings.ts
TBX='            const dx = pad.left - TB_PADDING_DEFAULTS.left, dy = pad.top - TB_PADDING_DEFAULTS.top;'
LAYER='            layer.style.padding = samePadding(applied, ABC_PADDING_DEFAULTS) ? "" : `${applied.top}px ${applied.right}px ${applied.bottom}px ${applied.left}px`;'
# T1: the defaults write an attribute (the legacy content group always translated)
mutate t1-default-translates $V '            this.container.attr("transform", padded ? `translate(${dx},${dy})` : null);' '            this.container.attr("transform", `translate(${dx},${dy})`);' P01,P06
# T2: a side lands on the wrong edge / is dropped
mutate t2-tb-left-ignored $V "$TBX" '            const dx = 0, dy = pad.top - TB_PADDING_DEFAULTS.top;' P02
mutate t2-tb-right-ignored $V '            const innerW = Math.max(0, w - dx - (pad.right - TB_PADDING_DEFAULTS.right));' '            const innerW = Math.max(0, w - dx);' P02
mutate t2-tb-bottom-dropped $V '            const fillH = Math.max(contentH + dy + pad.bottom, h);' '            const fillH = Math.max(contentH + dy, h);' P02
mutate t2-tb-title-stays $V '            this.titleEl.attr("transform", padded ? `translate(${dx},${this.titleDy(Math.max(dy, -4), reqPad.top !== TB_PADDING_DEFAULTS.top, strokes.top)})` : null);' '            this.titleEl.attr("transform", null);' P02,P07
mutate t2-abc-left-right-swapped $V "$LAYER" '            layer.style.padding = samePadding(applied, ABC_PADDING_DEFAULTS) ? "" : `${applied.top}px ${applied.left}px ${applied.bottom}px ${applied.right}px`;' P02
# T3: layout arithmetic keeps today's constants, so content is sized for a box the padding no longer leaves
mutate t3-tb-full-width $V '            const contentH = this.render(data, innerW, theme, hc);' '            const contentH = this.render(data, w, theme, hc);' P03
mutate t3-tb-y-title-follows-left $V '                    .attr("y", this.yTitleBaseline ?? 12 + Math.max(0, -this.legacyPadDx))' '                    .attr("y", 12)' P03
mutate t3-abc-width-ignores-padding $V '            const width = Math.max(0, w - applied.left - applied.right - bar);' '            const width = Math.max(0, w - 24 - bar);' P03
mutate t3-abc-height-ignores-padding $V 'layerBox.bottom - applied.bottom - body.getBoundingClientRect().top - 10' 'layerBox.bottom - 8 - body.getBoundingClientRect().top - 10' P03
# T4: the padding lands outside the visual's surface (on the root, or as a margin that uncovers it)
mutate t4-padding-on-root $V "$LAYER" '            if (!samePadding(applied, ABC_PADDING_DEFAULTS)) this.target.style.padding = `${applied.top}px ${applied.right}px ${applied.bottom}px ${applied.left}px`;' P04
mutate t4-margin-not-padding $V "$LAYER" '            layer.style.margin = samePadding(applied, ABC_PADDING_DEFAULTS) ? "" : `${applied.top}px ${applied.right}px ${applied.bottom}px ${applied.left}px`;' P04
# T5: the starvation rule never yields / yields below today's total / ignores the ladder
mutate t5-never-yields $P '    if (total <= allowed) return [a, b];' '    if (total <= allowed || total > 0) return [a, b];' P05
mutate t5-yields-below-today $P '    const allowed = Math.max(today, space - least);' '    const allowed = Math.max(0, space - least);' P05
mutate t5-tb-ignores-ladder $P '        TB_PADDING_DEFAULTS.left + TB_PADDING_DEFAULTS.right, tbWidthFloor(width));' '        TB_PADDING_DEFAULTS.left + TB_PADDING_DEFAULTS.right, 0);' P05
# T6: clamping
mutate t6-no-max-clamp $P '    return Math.min(PADDING_MAX, Math.max(PADDING_MIN, n)) + 0; // + 0 folds -0 to 0' '    return Math.max(PADDING_MIN, n) + 0;' P06
mutate t6-nan-passes $P '    if (typeof value !== "number" || Number.isNaN(value)) return fallback;' '    if (typeof value !== "number") return fallback;' P06
# pane: names from the literal fallback / one mode default for both modes
mutate p8-no-localization $V '        this.formattingSettingsService = new FormattingSettingsService(this.localizationManager);' '        this.formattingSettingsService = new FormattingSettingsService();' P08
mutate p8-tb-defaults-in-abc $S '        const defaults = abc ? ABC_PADDING_DEFAULTS : TB_PADDING_DEFAULTS;' '        const defaults = TB_PADDING_DEFAULTS;' P08
mutate_finish
