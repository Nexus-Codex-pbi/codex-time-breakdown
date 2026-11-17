#!/usr/bin/env bash
# Can the named ABC cases fail? Each mutation is a one-line deliberate defect in the ABC source; the named
# cases that guard it must FAIL while it is in place. Every file is restored with `git checkout -- <file>`
# and the tree must be clean afterwards. 1-32 are ported from pbiProgressBarCard fb3b3d8 (anchors
# renamed pbc-abc -> tb-abc), 33-36 guard the Time Breakdown binding and the Split squeeze. Prints "MUTATION <name>: <cases> failed (expected)" or a finding.
#   bash tests/abc_mutations.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
export TB_OUT="${TB_OUT:-/tmp/tb-abc-harness}"
[ -z "$(git status --porcelain -- src)" ] || { echo "REFUSE: src is not clean"; exit 2; }
fail=0
mutate() {  # name file anchor replacement cases-that-must-fail
  local name="$1" file="$2" anchor="$3" replacement="$4" cases="$5"
  local n; n=$(python3 -c 'import sys; print(open(sys.argv[1]).read().count(sys.argv[2]))' "$file" "$anchor")
  if [ "$n" != "1" ]; then echo "MUTATION $name: anchor matched $n times (need exactly 1)"; fail=1; return; fi
  python3 - "$file" "$anchor" "$replacement" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, 'w').write(s.replace(a, r))
PY
  # optional second patch in the same run (ALSO_FILE/ALSO_ANCHOR/ALSO_REPL), e.g. the test reference
  if [ -n "${ALSO_FILE:-}" ]; then
    python3 -c 'import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1, "ALSO anchor matched %d times" % s.count(a)
open(p, "w").write(s.replace(a, r))' "$ALSO_FILE" "$ALSO_ANCHOR" "$ALSO_REPL"
  fi
  node "$HERE/build.cjs" > "$TB_OUT/mutation-build.log" 2>&1 || { echo "MUTATION $name: build failed"; cat "$TB_OUT/mutation-build.log"; }
  out=$(python3 "$HERE/abc_tests.py" --only "$cases" 2>&1); rc=$?
  git checkout -- "$file"
  if [ -n "${ALSO_FILE:-}" ]; then git checkout -- "$ALSO_FILE"; fi
  failed=$(echo "$out" | sed -n 's/^FAIL \([A-Z][0-9]*\) .*/\1/p' | paste -sd, -)
  echo "MUTATION $name: $(echo "$out" | tail -1) -> failed [${failed}] (exit $rc)"
  if [ "$rc" -eq 0 ]; then echo "MUTATION $name: CASES CANNOT SEE THIS DEFECT"; fail=1; fi
  [ -z "$(git status --porcelain -- src tests/abc_reference.py)" ] || { echo "MUTATION $name: tree not clean after revert"; fail=1; }
}
# 1. before rule: an item that STARTS exactly at the A cutoff would join A ([80,15,5] -> A gets r0 and r1)
mutate before-rule src/abc.ts 'cls = compareShareToCut(sumBefore, scaledTotal, settings.aCut) < 0 ? "A"' 'cls = compareShareToCut(sumBefore, scaledTotal, settings.aCut) <= 0 ? "A"' B07,B12,S04,C01
# 2. fold drops its first member (an "N more" row that selects one row fewer than it says)
mutate fold-members src/abc.ts 'cumBefore: members[0].cumBefore, cumAfter: members[members.length - 1].cumAfter,
                members: members.map(m => m.index),' 'cumBefore: members[0].cumBefore, cumAfter: members[members.length - 1].cumAfter,
                members: members.map(m => m.index).slice(1),' S07,S09
# 3. a class/fold mark selects only its first member (the fallback the plan forbids)
mutate first-member-select src/visual.ts 'const selectionOf = (): ISelectionId[] => mark.members.map(idOf);' 'const selectionOf = (): ISelectionId[] => mark.members.slice(0, 1).map(idOf);' B05,B14,S03,S09,S10
# 4. exactly-cap received count no longer reads as unverified
mutate completeness-cap src/abc.ts 'if (received >= cap) return "unverified";' 'if (received > cap) return "unverified";' B18
# --- fix batch: the strengthened cases (T1-T5) and the tie-break (C2) ---
# 5. T1: class marks select nothing (S10 must see empty, not fixture-derived, sets)
mutate select-nothing src/visual.ts 'const selectionOf = (): ISelectionId[] => mark.members.map(idOf);' 'const selectionOf = (): ISelectionId[] => [];' S10
# 6. T2: Class-Marked Rows draws no rows once there are more than 1,000 items
mutate rows-empty-over-1000 src/visual.ts 'renderClassRows(body, model, foldRows(model.rows, limit), palette, host, box)' 'renderClassRows(body, model, foldRows(model.rows, limit).filter(() => model.itemCount <= 1000), palette, host, box)' B18
# 7. T3: marks lose the tb-abc-mark class (S15 must count exactly)
mutate mark-class-dropped src/visual.ts 'node.classList.add("tb-abc-mark");' 'node.classList.add("tb-abc-marked");' S15
# 8. T4: the ABC body is hidden (B16/S14 must demand visible content before checking overlap)
mutate body-hidden src/visual.ts 'body.style.setProperty("--tb-abc-focus", palette.accent);' 'body.style.setProperty("--tb-abc-focus", palette.accent); body.style.display = "none";' B16,S14
# 9. T5: folding emits no folds (S05/S06 fold preconditions)
mutate no-folds src/abc.ts 'if (members.length === 0) continue;' 'if (members.length >= 0) continue;' S05,S06
# 10. T5: the split items total is one short (S03 must assert totals)
mutate split-total-short src/abcRenderers.ts 'host.t("Abc_TotalSuffix", itemsText(host, model.itemCount))' 'host.t("Abc_TotalSuffix", itemsText(host, model.itemCount - 1))' S03
# 11. C2: the label breaks ties again
mutate label-tiebreak src/abc.ts '        if (a.value !== b.value) return b.value - a.value;
        if (keyOf) {' '        if (a.value !== b.value) return b.value - a.value;
        if (a.label !== b.label) return a.label < b.label ? -1 : 1;
        if (keyOf) {' C02,S06
# --- finish review round 2: layout items L1-L5 (cases F01-F05) ---
# 12. L1: a clashing label no longer drops a tier (labels overlap at the same height)
mutate no-tiers src/abcRenderers.ts 'for (let tier = 0; tier < Math.max(1, n); tier++) {' 'for (let tier = 0; tier < 1; tier++) {' F01,R01
# 13. L2: names never stack, so they truncate on a narrow card with a large font
mutate never-stacked src/abcRenderers.ts 'const stacked = !bare && nameRoom < 6 * f;' 'const stacked = false;' F02
# 14. L3: the compact switch goes back to a fixed 480px
mutate compact-480 src/abcRenderers.ts 'const compact = box.width / f < 40 || (box.shed || 0) >= 1;' 'const compact = box.width < 480 || (box.shed || 0) >= 1;' F03
# 15. L4: the height fill never grows past the minimum layout
mutate no-fill src/abcRenderers.ts 'if (!(available > 0) || root.getBoundingClientRect().height >= available) return;' 'if (available > 0) return;' F04,R03
# 16. L5: twin labels always stay beside the track, however squeezed
mutate twin-beside src/abcRenderers.ts 'if (bodyWidth - need - 8 >= 0.4 * rowWidth) return;' 'if (bodyWidth >= 0) return;' F05
# --- Codex re-review round 3: X1-X5 (cases X01-X05; X3 strengthens S15/B16/S14) ---
# 17. X1: a loose fixed tolerance merges distinct cut-offs again (80.0000000001 reads as 80)
mutate loose-cut-tolerance src/abc.ts 'const tolerance = ABC_CUT_ULPS * Number.EPSILON * Math.max(' 'const tolerance = 1e-9 * Math.max(' X01
# 18. X2: the rule text rounds the configured cut-offs to whole percents
mutate rule-text-rounded src/visual.ts 'cutExact(settings.aCut), cutExact(settings.bCut))],' 'String(Math.round(settings.aCut)), String(Math.round(settings.bCut)))],' X02
# 19. X3a: Class-Marked Rows drops every other view row at rowLimit 1 (S15 must count exactly)
mutate rows-sparse-at-1 src/visual.ts 'renderClassRows(body, model, foldRows(model.rows, limit), palette, host, box)' 'renderClassRows(body, model, foldRows(model.rows, limit).filter((v, i) => settings.rowLimit !== 1 || i % 2 === 0), palette, host, box)' S15
# 20. X3b: the ABC body is painted fully transparent (display stays block)
mutate body-transparent src/visual.ts 'body.style.setProperty("--tb-abc-focus", palette.accent);' 'body.style.setProperty("--tb-abc-focus", palette.accent); body.style.filter = "opacity(0)";' B16,S14
# 21. X4: marks lose their accessible description
mutate no-describedby src/visual.ts 'node.setAttribute("aria-describedby", describedBy);' 'void describedBy;' X04
# 22. X4: keyboard focus opens no tooltip
mutate focus-no-tooltip src/visual.ts 'showTip(rect.left + rect.width / 2, rect.bottom);' 'void rect;' X04
# 23. X5: a saved out-of-range rowLimit reaches the classifier unclamped (error state again)
mutate rowlimit-unclamped src/visual.ts 'rowLimit: clampRowLimit(card.rowLimit.value),' 'rowLimit: Number(card.rowLimit.value),' X05,B12,C04
# 24. X5: the pane loses the max validator
mutate rowlimit-no-max src/settings.ts '            maxValue: { type: powerbi.visuals.ValidatorType.Max, value: 500 },
        }
    });' '        }
    });' X05
# --- Codex re-review round 4: Y1-Y3 ---
# 25. Y1: a cut-off below 1e-6 prints as a plain decimal even when that rounds it to 0
mutate cut-exact-zero src/abcRenderers.ts 'return Number(plain) === v ? plain : text;' 'return plain;' X02
# 26. Y2: foldRows returns nothing at rowLimit 1 (S15 must not take its count from foldRows)
mutate fold-empty-at-1 src/abc.ts 'const limit = Math.max(0, Math.floor(rowLimit));' 'if (rowLimit === 1) return view; const limit = Math.max(0, Math.floor(rowLimit));' S15
# 27. Y3: the cut-off tolerance widens to 40 ulps (X06 holds misses within 2x the 16-ulp nominal)
mutate cut-ulps-40 src/abc.ts 'export const ABC_CUT_ULPS = 16;' 'export const ABC_CUT_ULPS = 40;' X06
# --- Codex re-review round 5 (tests only): Z1, Z2 ---
# 28. Z1: every production fold value sum is 0 (S07 must check production, not the reference)
mutate fold-valuesum-zero src/abc.ts 'cls, count: members.length, valueSum: Number.isFinite(rawSum) ? rawSum : null, share,' 'cls, count: members.length, valueSum: 0, share,' S07
# 29. Z1: production folding drops the C fold (the reference keeps it)
mutate fold-drop-c src/abc.ts 'if (members.length === 0) continue;' 'if (members.length === 0 || cls === "C") continue;' S05,S07
# 30. Z1: production AND the reference drop the C fold (S05's hard-coded literal must still see it)
ALSO_FILE=tests/abc_reference.py ALSO_ANCHOR='        if not mem:
            continue' ALSO_REPL="        if not mem or c == 'C':
            continue" \
mutate fold-drop-c-both src/abc.ts 'if (members.length === 0) continue;' 'if (members.length === 0 || cls === "C") continue;' S05
# 31. Z2: production ranks tied keys by first code point instead of UTF-16 code units
mutate rank-code-point src/abc.ts 'if (ka !== kb) return ka < kb ? -1 : 1;' 'if (ka !== kb) return (ka.codePointAt(0) ?? 0) !== (kb.codePointAt(0) ?? 0) ? (ka.codePointAt(0) ?? 0) - (kb.codePointAt(0) ?? 0) : (ka < kb ? -1 : 1);' X07
# 32. Z2: the reference orders keys by Python code point again
mutate reference-code-point tests/abc_reference.py "utf16_units(keys[r['index']]) if keys else ()" "keys[r['index']] if keys else ''" X07
# --- Time Breakdown port ---
# 33. the Total is ignored: segments rank even when a Total is bound
mutate total-ignored src/abc.ts 'if (totals.length === 1) {' 'if (false) {' B04,B05
# 34. a blank/text segment reading is summed as 0 instead of excluding the row (1180.2.4)
mutate segment-null-as-zero src/abc.ts 'if (readings.some(r => r === null)) { excluded++; continue; }' 'if (false) { excluded++; continue; }' B04
# 35. the legend and states print the role name instead of the measure's display name
mutate measure-role-name src/abc.ts 'measureName: totals[0].source.displayName ?? "", source: "total" };' 'measureName: "totalValue", source: "total" };' B04,R06
# 36. the narrow-card squeeze is gone: Split scrolls at 176x456 again
mutate split-no-squeeze src/abcRenderers.ts 'if (box.height > 0 && root.getBoundingClientRect().height > box.height && (barMin > barFloor || gapMin > gapFloor)) {' 'if (false) {' R07
# leave the bundle matching the (restored) source
node "$HERE/build.cjs" > /dev/null 2>&1
[ -z "$(git status --porcelain -- src)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; fail=1; }
exit $fail
