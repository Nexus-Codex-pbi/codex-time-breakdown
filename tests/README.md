# Time Breakdown test harness

Browser harness for pbiTimeBreakdown, adapted from the pbiProgressBarCard harness
(feat/abc-classification @ fb3b3d8). Nothing here reaches the .pbiviz package:
`tests/package_check.sh` greps the built package for the harness sentinel.

All output (bundle, renders, receipts, logs) goes to `$TB_OUT` (default
`/tmp/tb-abc-harness`), never into the repo, so a re-run never rewrites a tracked file.

Needs: global `powerbi-visuals-tools` 7.0.2 (typescript, webpack, less), the repo's
`node_modules` (ajv, powerbi-visuals-api), Python Playwright with Chrome.
The machine is shared: run render scripts one at a time.

## The legacy control (Phase 0)

`tests/baselines/` holds the DOM serialisation (`dom/*.txt`, `normalize.js`) and PNG of
every legacy case rendered from main @ d0280c1 before any ABC code existed
(`manifest.json`: source commit, Chrome, pbiviz, Playwright versions).
Cases: 18 fixtures (`fixtures.json`) x light/dark x narrow 360x520 / wide 1024x560,
plus high contrast wide and light tiny 190x360 = 108.

| Script | What it proves |
| --- | --- |
| `bash tests/control.sh` | Rebuilds the current source, renders the 108 cases with the `displayMode` object absent, set to the default (`timeBreakdown`) and set to an unknown value; each must be byte-identical (DOM and PNG) to the baseline. Then `pane_check.py`. |
| `python3 tests/pane_check.py` | The Time-breakdown-mode format pane (every card, slice, value) per fixture equals main's, excluding only the cards this branch adds (`displayMode`, `contentPadding`; `abcSettings` is hidden outside ABC). |
| `bash tests/mutation_check.sh` | The control can fail: a formatting-object positive control (barHeight 21) and source mutations (geometry, text, empty state, pane label) must each be reported as differences. Needs a clean `src`. |
| `node tests/schema_check.cjs <main-sha>` | capabilities.json is additive: roles and mappings deep-equal, no pre-existing object or property changed, schema valid. |
| `bash tests/package_check.sh` | Builds HEAD and main packages and compares them; the harness sentinel must be absent; `content.css` must carry the stylesheet (fix round 3). |

## ABC Classification (Phase 1)

| Script | What it proves |
| --- | --- |
| `python3 tests/abc_tests.py [--only B07,S04] [--json OUT]` | The 66 named cases (ported from pbiProgressBarCard fb3b3d8, adapted to Time Breakdown's roles, plus R07). Expected classes come from the independent reference `abc_reference.py`; pure cases call `src/abc.ts` through `abc_pure.cjs`. |
| `bash tests/abc_mutations.sh` | 36 one-line defects (32 ported, 4 Time Breakdown); the cases named for each must fail. Needs a clean `src`. |
| `python3 tests/overlap_check.py [OUT.json]` | 3 styles x 6 fixtures x light/dark/HC x narrow/wide: no text overlap, horizontal clip, truncated number or bad geometry (receipt in `$TB_OUT`). |
| `python3 tests/abc_render.py [--out DIR]` | Screenshots of every style and edge state (default `$TB_OUT/abc-screenshots`). |

Ranking value: the Total when exactly one Total column is bound; otherwise the row's compensated
sum of its bound segments (a finite negative segment rejects the classification, checked before a
blank sibling could exclude the row; a row with any blank, nonnumeric or nonfinite segment is
excluded and counted; a negative Total rejects the classification). Sort Order is ignored.

## Fix rounds

| Script | What it proves |
| --- | --- |
| `python3 tests/fix1_tests.py [--only Q02]` / `bash tests/fix1_mutations.sh` | Review findings F1-F10 and the test items (Q01-Q14). |
| `python3 tests/fix2_tests.py [--only G04]` / `bash tests/fix2_mutations.sh` | Codex ruling 2026-11-17 (G01 negative segment before blank exclusion, G02 compensated segment sums, G03 exclusion wording, G04 "Ranked by" source in every style / tooltip / description) and G05, the load-independent 30,000-row cost guard (identity keys O(rows) per update, body draws per update, DOM nodes bounded by the row limit). Expected texts are the ruling's copy; expected sums are exact Fraction arithmetic. |

### Fix round 3: the stylesheet ships

pbiviz 7 bundles `style/visual.less` into the package's `content.css` only when `src/visual.ts` imports it
(`import "./../style/visual.less"`); pbiviz.json's `style` field alone ships nothing. Every certified package
1.1.0.4 to 1.1.0.15 has no `css` key. `tests/build.cjs` no longer adds the stylesheet as its own entry: the
harness gets CSS only through that same import, so a source without it renders unstyled here as it would ship.

| Script | What it proves |
| --- | --- |
| `bash tests/package_check.sh` | also: `content.css` is non-empty, carries `.tb-abc-layer` and >= 50 of the stylesheet's class selectors (`TB_PKG_REF` packages another ref). |
| `python3 tests/packaged_bundle.py [--copy head\|main\|shipped] [--allow-no-css]` | Wraps `content.js` + `content.css` from a .pbiviz for `host.js` (`$TB_OUT/packaged`, `packaged-main`, `packaged-shipped`). |
| `TB_PACKAGED=1 bash tests/control.sh` | The legacy control and PANE on the packaged bundle (run `package_check.sh` first). |
| `bash tests/shipped_check.sh` | The 108 legacy cases from the head package (css shipped) equal the certified dist 1.1.0.15 package (no css), DOM + PNG: shipping the legacy rules moves nothing. |
| `python3 tests/packaged_abc.py` | 3 styles x light/dark/HC x 300x200/800x480 from the package: stylesheet applied, overlap clean, packaged == harness DOM + PNG. |
| `bash tests/style_mutation.sh` | The import removed (dangling commit): package check, packaged bundle and packaged render each fail; a build failure is a HARNESS ERROR. |

B18 and C04 report `mount_ms` (includes the harness sending the rows over the Playwright channel)
and gate the visual's own `update()` time at 5,000 ms; G05 is the gate that does not depend on load.

### Fix round 4: height shed, honest mutation runner, contrast, partial selection, timing

Each ABC style sheds by height until nothing is half drawn and nothing scrolls, from 200x150 up: Rows lowers
its item rows (the per-class "N more" folds always stay), Twin drops its foot and sub-lines, then shows one
line per class, then a one-line summary; Split drops the second bar's caption before it cuts a bar. The
caption yields once the chrome is shed and comes back when there is room. What is shed stays reachable
through the tooltip, the accessible name and the keyboard. When the body is still over at its last level,
the notices take a short form (one line per warning, the full text visually hidden and on hover) and the
fit runs again (H05). Any overflow counts (one pixel over still shows
a classic scrollbar), so S05, S15, C04 and X05 mount their 500-row cases on a tall card.

| Script | What it proves |
| --- | --- |
| `python3 tests/fix4_tests.py [--only H01]` | H01 504 renders (6 sizes x title on/off x padding default/0/16/32 x light/dark/HC, Chrome with real scrollbars): no half-drawn text, row or mark, no vertical scroll. H02 every class and category stays reachable by tooltip, accessible name and Tab. |
| `bash tests/fix4_mutations.sh` | The fix round 4 defects (shed disabled, a 1 px tolerance, folds dropped, ...): the named H cases must fail. |
| `bash tests/mutation_selftest.sh` | One injected example per runner path: dead anchor, tsc type error, build failure, checker exception, unknown case (each a HARNESS ERROR), a real defect (CAUGHT), a no-op (SURVIVED). |

All five mutation suites source `tests/mutate_lib.sh`. A mutant is caught only by a named case's FAIL line
whose detail is an assertion; a dead anchor, a `tsc --noEmit` failure (build.cjs emits through type
errors), a non-zero build exit, an unknown case or a checker exception is a HARNESS ERROR, counted apart
(the suite exits 2). Each suite ends `<LABEL> MUTATIONS: caught X, survived Y, harness errors Z (of N)`.

H03: default class marks carry a 1 px outline stepped toward the ink only as far as 3:1 against the card
and the track, and the track steps to 1.3:1 against the card (light, dark, background fill on and off).
An author's colours and high contrast are unchanged.
H04: a Split or Twin class mark with one member selected is shown selected, not dimmed.

Item 5: `UPDATE_TIMER` patches `Visual.prototype.update` on the harness bundle (a read-only module export)
and wraps each constructed instance on the packaged bundle (`ReviewVisual.Visual` is a factory there, so the
old prototype patch never reached it and B18/C04 summed an empty list to 0 ms). `update_total()` fails when
no update time was recorded.

### Fix round 5: Codex review at 11bf1e3

| Script | What it proves |
| --- | --- |
| `python3 tests/fix5_tests.py [--only K01]` | K01 item 1: the explanatory states (all-zero, blank and negative Totals with a long display name, a negative segment, no measure, two Totals, bad cutoffs) fit the card: 1302 renders in standards mode with real scrollbars, every style, 200x150 to 720x400, title on/off, padding default/0/16/32, dark and high contrast, plus three cards below the minimum. Nothing half drawn, nothing scrolls; padding yields before the text shortens; the short form keeps the full message in the DOM (the status text) and on hover. K02 item 2: tiny shares read as bounds against an exact Fraction oracle. K05 item 5: overall, class and fold amounts equal the correctly rounded exact sum. |
| `bash tests/fix5_mutations.sh` | The fix round 5 defects (state unfitted, tiny share handed a tenth, naive sums, ...): the named K cases must fail. |

Item 1: an explanatory state is fitted like the classes (`fitAbcState`): the full message in its inset, then the
inset tightened, then a short message (the full one visually hidden, still read, and on hover, with the notices in
their short form). The level that fits at the padding held to the defaults is the reference and padding above the
defaults yields only as far as that level needs. Below every level only whole lines of the short message show; on
a card too short for one line nothing is visible and the full text stays on hover and for screen readers. The
state is centred with `safe center`, so a text taller than its box starts at its top instead of spilling into the title.
P05 gives the state the same F3 allowance as the body (padding never yields past min(request, default)).

Item 2: truthful bounds beat an exact displayed sum. A non-zero share under half a tenth (fix round 6: or one that floors to
zero tenths) reads `<0.1%`, a partial
share that would read 100.0 reads `>99.9%`; such a set no longer adds up to 100.0 on screen. Ordinary sets keep
largest-remainder rounding and add up to 100.0. B13 now expects `pct(0.99996)` to read `>99.9%` (it read `99.9%`,
a measured figure for a share that rounds to 100.0).

Item 3: `mutate_lib.sh` gives a harness failure precedence over an assertion in the same run: a traceback or
exception line outside the PASS/FAIL lines, a duplicate or conflicting case result, or a missing or inconsistent
completion record (`<LABEL> CASES: p/n passed` last, counts equal to the PASS/FAIL lines, exit 0 only for
p == n > 0). `mutation_selftest.sh` adds Codex's mixed-outcome injection (HARNESS ERROR, suite exit 2) and a
runner that exits before its record: 9 paths.

Item 4: H03 measures colours as painted: the track composited over the surface, the fill over the track, the inset
outline over the fill, then the mark's effective opacity. A zero-alpha track measures 1:1. Codex's two survivors
(transparent-track, invisible-default-outline) are in `fix4_mutations.sh`.

Item 5: amounts use the compensated accumulator the shares use (`rawAmount`), null (shown as too large) past the
number range. Past 2^53 the formatter writes the double's shortest digits, so K05 compares a shown amount by the
double it names.

Item 6: `TB_DOCTYPE=1` makes every page start with `<!doctype html>` (standards mode, as Power BI's iframe). Unset,
the pages stay doctype-less (quirks mode), the mode the legacy baselines were rendered in, so the legacy control
does not change. Run any ABC suite both ways: `TB_DOCTYPE=1 python3 tests/abc_tests.py`.
`TB_WORKERS=n` bounds the Chrome render pool of H01 and K01 (default 6); `TB_WORKERS=1` keeps a run at two Chrome
instances on a loaded shared machine.

Item 7, Codex ruling (review at 11bf1e3): Rows at 200x150 keeps the three-fold minimum. A reader benefits from another
complete row when there is room, but empty space alone does not show that a row, its label and the required folds
fit; the measured 300x200 cases already restore individual rows. No change.

### Fix round 6: independent review 6 at 32c6575

| Script | What it proves |
| --- | --- |
| `python3 tests/fix6_tests.py [--only L01]` | L01 F2: every piece of text is whole or absent at 120x80 .. 200x150 and taller-than-wide tiles (every style, title on/off, padding default/0/16/32, light/dark/HC, standards mode, real scrollbars): no text cut sideways, no sideways overflow or horizontal scrollbar, a vertical scrollbar only where main (ABC off) scrolls the same card. L02 F3: a non-zero multiple under 0.005 reads `<0.01×`. L03 F4a: an explanatory state whose own text fits while the layer overflows takes a shorter level. L04 F4b: a negative segment of -0.3 rejects the classification. |
| `bash tests/fix6_mutations.sh` | The fix round 6 defects and review 6's two surviving mutants: the named L cases must fail. Finding 1's mutant is in `fix5_mutations.sh` (K02). |

F1: a share of half to one tenth that lost the largest-remainder hand-out floored to 0 units and printed `0.0%`. It now reads
`<0.1%` like a share under half a tenth; the other figures of the set still sum to 100.0. K02 adds the review's data (labels,
tooltips and accessible names, all three styles), `pctSet` direct calls, and a property test over 200,000 random sets
(every label truthful against an exact Fraction share, no non-zero share labelled as zero). `abc_pure.cjs` exposes `pctSet`.

F2: the fit read vertical overflow only, so below about 140 px of usable width a Rows body was wider than its box and cut
its Share figures at the right edge (`overflow-x: hidden`: no scrollbar reached them). After the fit settles, a Rows body
wider than its box fits again from level 4 (no tracks), and from level 5 (`ABC_ROWS_FIGURELESS`, chip and name; the Share
figure stays in the tooltip and the accessible name) when level 4 is still too wide. Level 5 is reached only by width.
Split and Twin cut their labels the same way on tiles about 100-120 px wide and 240+ px tall (found by the L01 sweep,
not by the review); a too-wide Split or Twin body fits again from its next level, up to its last.
P03 adds 120x80 and 160x100 for the ABC configurations.

F3: `multiple()` printed `0.00×` for 0.0018; a non-zero multiple that rounds to 0.00 reads `<0.01×`.

Not changed (inherited from main, `src/shared/numberFormat.ts`): scaled masks, literal suffixes and tiny values that print
as `0` beside a non-zero share (review 6 finding 4). Open; no ABC workaround.

Also open (found by L03, identical at 32c6575): a blank-Totals explanatory state on a tile 40-44 px tall with the title
on (40 px with it off) has no level that fits; the layer scrolls or cuts the short message. L03 sweeps from 48 px.

### Fix round 7: independent review 7 at 96cc35a

F3 note: the 999-tenth hand-out ties equal remainders by order only when the doubles agree, so 7997 / 1997 / 6 read
79.9 / 20.0 against fix5 K02's exact oracle (80.0 / 19.9); remainders within 1e-9 now tie (`fix5_mutations.sh`
remainder-float-tie).

F8 note: the whole-line viewport is never cut to its own padding or less. At 140..200x80 with a title, Twin's body
has a few px of content box and the first F8 version set a negative height (dropped by the browser while its
`flex: 0 0 auto` stayed), so the body grew to its content and stopped scrolling: fix6 L01 failed 12/2016. There the
viewport keeps its height and scrollbar, as at 96cc35a (`fix6_mutations.sh` snap-below-padding).

| Script | What it proves |
| --- | --- |
| `python3 tests/fix7_tests.py [--only M01]` | M01 F1: `0.0"%"` prints 1.23 as `1.2%` and 1e308 at `0.0%` prints digits, never `∞`. M02 F2: a larger card never shows fewer individual category readings (one card resized in 2 px steps: Rows sweeps widths 90..400 at heights 100/150/185/220/300 and heights 60..300 at widths 110/150/164/250/400; Twin and Split, which draw no individual rows, sweep 185 px and 164 px and fail if they ever show one; `TB_M02_RESUME=1` resumes an interrupted run; Rows/Twin/Split, title on/off, padding 0/16/32, 3/7/19 rows, both page modes; resize spot checks equal a fresh mount). M03 F3: beside a `<0.1%` bound the figures sum to at most 99.9 (rows, tooltips, accessible names; review 7's biased corpus and 200,000 random sets against an exact Fraction oracle). M04 F4: 1e300 beside 1e-100 never prints a zero share, `0.00×` or an unqualified 100%. M05 F5: a positive amount the format rounds to zero shows its first significant digit or a truthful bound. M06 F6: no figure cut sideways at 90x60 (648 renders). M07 F7: a blank-Totals card 40..60 px tall has no outer or layer scroller, a whole message line, and a title that yields into the hover text and the accessible name. M08 F8: a scrolling detail viewport rests on whole lines at its first and last positions (real scrollbars). |
| `bash tests/fix7_mutations.sh` | One mutant per finding (two for F1, F4, F5, F7): the named M case must fail. |
| `python3 tests/format_check.py` | Step 0 (`src/shared/numberFormat.ts` copied from `_shared`): with ABC off, A renders the 108 legacy cases in six formats without quoted or escaped text and requires DOM + PNG identical to the shipped 1.1.0.15 package; B renders a format matrix (plain, currency, active percent, quoted percent, quoted unit, huge percent, sections) and requires every text that differs from the shipped package to be a registered delta (`DELTAS`) in one of the four owner-approved classes (registered 2026-11-20: quoted percent, quoted unit, huge percent, text zero section; plain, currency and active percent are identical; the huge-percent delta also drops the comparison note and the `∞%` axis ticks that no longer fit beside a 310-digit label, flagged for the owner; in A the two percent formats differ only on the `extreme` fixture's 1e308 and MAX, which the gate accepts only when the difference is that class alone). Run `package_check.sh`, `packaged_bundle.py` and `packaged_bundle.py --copy shipped --allow-no-css` first. |

F2: the height ladder folded rows to keep the tracks and scale; at 164x185 that replaced three named rows with two folds that
the trackless level (160x185's layout) kept. When a Rows layout folded rows by height, the trackless (4) and figureless (5)
candidates are laid out too and the one keeping the most individual rows wins (ties keep the lighter level; a candidate that
scrolls where the best so far does not, or that cuts more row text, never wins: abc_tests B16/F02 caught level 4 truncating names and breaking `19.7%` at 240 px, which the first version of the choice reached). M02 found the figureless case (7 rows, 90 -> 92 px at 100 px tall). M02 also found the title rung: at 140 px wide
the title took its height from the rows (7 rows at 100 px tall: 1 named row at 138 px, 0 at 140). When the title costs
individual rows the card is laid out without it as well and the layout keeping more rows wins (ties keep the title); a
yielded title is read first (visually hidden). The candidate layouts cost draws: fix2 G05's caps rise for Rows at
30,000 rows (500-row limit, narrow card: 3 -> 9 per update; 160x70: 12 -> 22), measured, with the cause in the case's
comments; a cheaper order (lightest candidate drawn last, so a tie needs no second layout) is noted, not built. F6: Twin gains a last level (`ABC_TWIN_FIGURELESS`) that drops the summary figures beside the scrollbar; they stay
in the tooltip and the accessible name. F7: the outer frame is `overflow: hidden` in ABC mode (the corner signature's fixed
56 px brackets gave a 42 px card scrollbars on both axes; Time breakdown mode restores `auto`), and when the title and the
message cannot both fit, the title yields: its text is read first (visually hidden) and leads the state's hover text.
F8: a scrolling body is cut to the tallest height whose edges cross no visible text line at the top and bottom rest.

Open: scale commas (`#,0.0,,"M"` prints 4,567,890.0; shared file, owner decision), review 7 finding 9 (forced Dark/Light
replaces the author's title and background colours; `src/shared/codexThemeSettings.ts`), and the Low (d3-selection's html
helper ships in the certified package too).

### Fix round 8 (head 381845f)

T1, Step S: `src/shared/numberFormat.ts` copied from `_shared` (9109c824, commit alone). `tests/fix7_mutations.sh`'s two step-0
mutants are re-anchored on that copy. Every changed text is a named class, none re-baselined:

| Class | Where measured | What changes (customer wording in `format_check.py` DELTAS) |
| --- | --- | --- |
| NO_GROUPING_COMMA | Part B no-format, grouping-none, grouping-literal, grouping-sections; Part A '0.00' and the legacy controls (format '0') on the "extreme" fixture | no thousands separator unless the format has a grouping comma |
| AUTHOR_COLOUR (T3) | legacy "codex-dark" (Dark mode, author Background #f4f1ea): every format and the legacy controls | the Background is painted as set and the default inks adapt to it; DOM line for line the same except colour values |
| SIGNIFICANT_DIGITS | Part A '#,0.0', '$#,0.00', '#,0;(#,0)', '0.00' and the legacy controls on "extreme" (1.7976931348623157e308) | 16 significant digits then zeros (was 17) |
| SCALE_COMMA | Part B scale-comma, scale-comma-millions | `#,0.0,"K"` prints `7,734,817.0,K` as Microsoft's FormattingUtils does (was `7,734,817.0`); Desktop is the reference |
| BINARY_ROUNDING | Part B percent-rounding | 0.1235 at 0.0% reads 12.3% (was 12.4%) |
| NAMED_FORMAT | Part B standard-N, F, C, General Number, Fixed, Standard, Percent | .NET standard formats print as .NET does; Fixed, Standard and Percent print what the shared formatter prints (Desktop is the reference) |

Unchanged: grouping-comma (`#,0.00`) and negative-zero (`-0.0001` at `0.0`, no visible label) are identical. The Part A
and legacy-control predicate is `tests/copy_classes.py` (planted-digit, planted-unit and planted-text negative controls
fail it); `control.sh` and `shipped_check.sh` print `NAMED <case> <classes>` for each such case.

| Script | What it proves |
| --- | --- |
| `python3 tests/fix8_tests.py [--only N02]` | N02 T2: every printed number goes through the shared `formatModelNumber`: under de-DE no figure prints a point between digits (ABC shares, bounds, multiples, counts, rule cutoffs; Time breakdown totals, delta chips, ticks) and with no model format a tick of 1000 or more prints no thousands separator. |
| `bash tests/fix8_mutations.sh` | One mutant per fix round 8 item: the named N case must fail. |

T2: `src/numberText.ts` prints every figure the visual derives itself through `formatModelNumber`, with a format written for
the precision it needs (shares `0.0%`, bounds `<` + `0.1%`, multiples `0.00"×"`, delta chips `0"%"`, counts `#,0`, on-chart
cutoffs `0.#`, rule cutoffs the places of their shortest round-trip form or `0E+0` past 20 places, ticks with no model format
`0.00` with no grouping, ticks finer than 20 places `0.00E+0`). In en-US every one of these prints the same text as the old
`toFixed` / `toLocaleString` / `String` path except: a tick of 1000 or more with no format loses its thousands separator, an
exponent tick reads `1.00E-25` (was `1.00e-25`), a rule cutoff below 1e-20 reads `1E-21` (was `1e-21`; abc_tests Y1
updated). Under another locale every figure takes the locale's separators (de-DE `12,3%`). `abc_pure.cjs` transpiles
`numberText.ts` and the shared formatter beside `abcRenderers.ts`; `host.js` takes `config.locale` (default en-US).

T3 (owner 2026-11-21, "a colour the author set is drawn verbatim in every theme mode outside high contrast"; there is no
"Keep report colours" option): `authorInk` in `src/visual.ts` replaces the shared `forcedInk` at the title, category
and total inks (an author ink is no longer swapped for the mode's default when it reads below 4.5:1 on the Codex
surface), and a Background colour the author set is painted at the Background card's transparency under Light, Dark and
Neon (the mode's surface token paints only an unset Background). N03 proves both in all four modes and that high
contrast still replaces them; renders with no author colour are DOM-identical to the commit before.

For a shared round: the canonical `_shared/theme/codexThemeSettings.ts` (fc410405) still paints the mode's surface token
over an author-set Background and its `forcedInk` / `forcedChrome` still replace an author ink or chrome colour that
reads below 4.5:1 (1.3:1 for chrome) on the Codex surface. This visual keeps author colours in its own code (outside
`src/shared`); the shared resolver should take the author's Background (`backgroundColorIsUnset`) and drop the
contrast swap so every visual draws author colours verbatim.

T4 (owner 2026-11-21, selection as in Power BI's own visuals). Present before this round: the other marks dim to 0.35
opacity (colours unchanged), a click on empty space or padding clears, Ctrl or Cmd click adds, `applySelection` runs on
every update and from `registerOnSelectCallback`, the context menu opens on empty space with an empty selection id,
high contrast keeps a foreground outline. Missing and added: Shift-click adds to the selection like Ctrl-click (Time
breakdown rows and ABC marks, mouse and Enter/Space). N04 + two mutants.

Legacy-baseline cases outside `control.sh` (abc B01, B03; padding P01) accept a difference from their baseline only when
`copy_classes.legacy_classes` names it, exactly as `control.sh` does; P01 still requires absent == explicit default at
head for such a case. No baseline was re-taken. abc S03 and fix5 K05 read the ABC total under format `'0'`, which has no
grouping comma, so they expect the plain digits (`45813`, `10000000000000012`). The format check's no-format delta was
re-measured after T2 (its ticks lose the separator with the labels).

T6 (fix2 G05 caps): not reached. Instrumented at 381845f's logic (standards mode, two updates per mount): rows/500 distinct
narrow draws 9 per update (the original fit 3, level 4 two, level 5 two, the winner's redraw two); below minimum (160x70)
an instrumented 25 per update (a probe counter, not G05's own), of which the original fit alone is 13. 3 and 12 cannot be
reached without changing what is drawn; the caps stay 9 and 22. The same draws carry the 30,000-row timing against 96cc35a (ratio about 1.7 to 2.0 at 381845f and at every round 8
commit), so that bar is not met either and is not a round 8 regression.

T5: the fix round 7 title rung's cut guard (`this.abcCutTexts(yielded) > cutWith`) had no catcher. N05 (Rows, 140x120,
twelve rows with long names, title 14 and 20 px) is a card where yielding the title gains two rows only by cutting two
names, so the guard alone keeps the title; `title-rung-cut-guard` in `tests/fix8_mutations.sh` drops the clause.

## Content padding (Phase 2)

| Script | What it proves |
| --- | --- |
| `python3 tests/padding_tests.py [--only P02] [--json OUT]` | P01-P08: defaults identical to the pre-padding head (`TB_PAD_BASE`, default 4493332), each side moves its edge by exactly N, nothing crosses the padded box, padding strips reach the context menu, the starvation rule, clamping, composition, the pane card. Pure checks call `src/padding.ts` through `padding_pure.cjs`. |
| `bash tests/padding_mutations.sh` | 19 one-line defects; the cases named for each must fail. Needs a clean `src`. |
| `python3 tests/padding_render.py [--out DIR]` | Captures: 7 modes x light/dark/HC x narrow/wide x padding default/0/32. |

Defaults are today's spacing: Time breakdown 8/12/0/12 (rows 8 px under the title band, 12 px
sides, content ends at the last axis line), ABC 8/12/8/12 (the layer's own padding). Time
breakdown applies padding as layout arithmetic (rows laid out in a width narrowed by the sides'
change from 12, content moved by left - 12 / top - 8); at the defaults no attribute is written.

Regenerate baselines only from main's source (`render.py --out tests/baselines`, then
`make_manifest.py`); a baseline rendered from a feature branch proves nothing.

## desk4: bookmark restore (the VW/AT Desktop class)

Desktop restores a bookmark's selection as ids rebuilt from the saved selectors: equal to the rows' ids, with another
`getKey()` text. `tests/host.js` now plays that (`receipts.hostRestore(indices)`; identity equality compares `canon`,
not the key text) and keeps the restored ids for `getSelectionIds()`. `fix8_tests.py --only N07` judges Time breakdown
rows and ABC marks after the callback and after an update with no click; `restore-by-key` in `tests/fix8_mutations.sh`
matches by key text again and N07 must fail.

## desk10b: rows scroll again (the "N more" fold is retired)

Owner ruling (Desktop report on 92833f2): rows taller than the card scroll with the last row in view partly cut,
as Power BI's table does; "1 more" could not be clicked. The 9ad7f2c fold and the a802d97 re-record are reverted:
the 18 battery-seg / battery-total / many-rows baselines are the originals again and `fold_rerecorded.json` is gone.
`fix8_tests.py --only S01` asserts the cue (no "N more" text, the content scrolls, a row in view is partly cut at the
bottom edge at 400x225 and 300x150, where the edge falls part-way down a row, the last row is reached whole by scrolling); `fold-back` in `tests/fix8_mutations.sh` must fail it.

## desk13 (legend under the vertical scrollbar)
`python3 tests/fix8_tests.py --only S02`: at 400x250, 300x200, 160x100 and 760x400 with real scrollbars the card never
scrolls sideways and no legend label ends past the scroll box's right edge (a shortened label keeps its full text as a
tooltip). The rows scroll with a real vertical scrollbar (4ac85e0, as main d0280c1); the layout now runs once more in
the width the bar leaves. 92833f2 (the "N more" fold) never scrolled, so it never showed this; main does. Mutant
`bar-width-ignored` in `tests/fix8_mutations.sh`.
