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
| `bash tests/package_check.sh` | Builds HEAD and main packages and compares them; the harness sentinel must be absent. |

Regenerate baselines only from main's source (`render.py --out tests/baselines`, then
`make_manifest.py`); a baseline rendered from a feature branch proves nothing.
