#!/usr/bin/env python3
"""FORMAT CHECK (fix round 7, step 0). src/shared/numberFormat.ts was copied from _shared (quoted text printed, a quoted
percent sign is text, huge finite percentages print digits, a text-only zero section prints its text). With ABC off
(the certified Time breakdown mode) the head package is compared with the shipped 1.1.0.15 package:

  A  formats with NO quoted or escaped text: the 108 legacy cases (tests/fixtures.json matrix) with every measure in each
     format must stay DOM + PNG identical to the shipped package, format by format.
  B  a format matrix (plain, currency, active percent, quoted percent, quoted unit, huge percent, sections): every text
     that differs from the shipped package must be a REGISTERED delta (DELTAS: exact head-only and shipped-only texts,
     each in one of the four owner-approved classes, with its customer wording); an unregistered difference, a
     registered delta that does not occur, or a geometry-only difference fails. Cases with no registered delta must be
     DOM + PNG identical.

  bash tests/package_check.sh && python3 tests/packaged_bundle.py && python3 tests/packaged_bundle.py --copy shipped --allow-no-css
  python3 tests/format_check.py [--part A|B]
Prints "FORMAT A <format>: N/108 identical ..." per format, "FORMAT B <case>: ..." per case, then
"FORMAT CHECK: A x/y formats identical, B p/q cases as registered". Exit 1 on any failure, 2 on a harness error.
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

OUT = Path(os.environ.get('TB_OUT', '/tmp/tb-abc-harness'))
SIDES = {'shipped': OUT / 'packaged-shipped' / 'bundle' / 'visual.js', 'head': OUT / 'packaged' / 'bundle' / 'visual.js'}
MEASURES = ('s1', 's2', 's3', 'total', 'total2')

# A: no quoted or escaped text anywhere in the format
PLAIN_FORMATS = ['0.00', '#,0.0', '0.0%', '$#,0.00', '#,0;(#,0)', '0.0%;-0.0%;0.0%']

# B: the matrix. rows are Time breakdown rows (category + segments + Total)
BASE_ROWS = [{'category': 'Battery Not Available', 's1': 1.12, 's2': 2.5, 's3': 4.0, 'total': 7.62},
             {'category': 'Battery Sold', 's1': 0.8, 's2': 1.8, 's3': 3.0, 'total': 5.6},
             {'category': 'Battery Swapped', 's1': 1.23, 's2': 0, 's3': 3.5, 'total': 4.73}]
HUGE_ROWS = [{'category': 'Depot A', 's1': 1e308, 'total': 1e308}, {'category': 'Depot B', 's1': 5e307, 'total': 5e307}]
MATRIX = {
    'plain': (BASE_ROWS, '0.00'),
    'currency': (BASE_ROWS, '$#,0.00'),
    'active-percent': (BASE_ROWS, '0.0%'),
    'quoted-percent': (BASE_ROWS, '0.0"%"'),
    'quoted-unit': (BASE_ROWS, '0.0" kg"'),
    'huge-percent': (HUGE_ROWS, '0.0%'),
    'sections': (BASE_ROWS, '$#,##0;($#,##0);"-"'),
}

# Registered deltas: case -> (approved class, customer wording, head-only texts, shipped-only texts), measured
# 2026-11-20 at fix round 7 (head vs shipped 1.1.0.15, ABC off, narrow light). The four approved classes (owner,
# "match what Power BI prints"): QUOTED_TEXT, QUOTED_PERCENT, HUGE_PERCENT, TEXT_ZERO_SECTION.
DELTAS = {}


def texts_of(dom):
    return [line.strip()[1:-1] for line in dom.splitlines() if line.strip().startswith('"')]


def render_side(side, jobs):
    """jobs: [(name, fixture, theme, vp)] -> {name: (dom, png sha, finding)} rendered with the side's bundle."""
    out = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for name, fixture, theme, vp in jobs:
            d = OUT / 'format-check' / side
            r = render.render_case(browser, SIDES[side], name, fixture, theme, vp, {}, d, png=True, dom_out=True)
            bad = r.get('exception') or r.get('pageErrors') or r.get('renderingFailed')
            out[name] = ((d / 'dom' / f'{name}.txt').read_text() if (d / 'dom' / f'{name}.txt').exists() else None,
                         r.get('pngSha256'), bad)
        browser.close()
    return out


def with_formats(fixture, fmt):
    f = dict(fixture)
    f['formats'] = {k: fmt for k in MEASURES}
    return f


def part_a(fixtures):
    names = render.baseline_fixtures()
    jobs = []
    for i, fmt in enumerate(PLAIN_FORMATS):
        for case, fx, theme, vp in render.case_matrix(names):
            jobs.append((f'A{i}__{case}', with_formats(fixtures[fx], fmt), theme, vp))
    res = {s: render_side(s, jobs) for s in SIDES}
    ok_formats = 0
    for i, fmt in enumerate(PLAIN_FORMATS):
        mine = [j[0] for j in jobs if j[0].startswith(f'A{i}__')]
        same, diff, findings = 0, [], []
        for n in mine:
            a, b = res['shipped'][n], res['head'][n]
            if a[2] or b[2]:
                findings.append(n)
            if a[0] is not None and a[0] == b[0] and a[1] == b[1]:
                same += 1
            else:
                diff.append(n)
        print(f'FORMAT A {fmt!r}: {same}/{len(mine)} identical to the shipped package (DOM + PNG; render findings {len(findings)})')
        for n in (diff + findings)[:5]:
            print('  DIFFERS' if n in diff else '  FINDING', n)
        ok_formats += (same == len(mine) and not findings)
    return ok_formats, len(PLAIN_FORMATS)


def part_b():
    jobs = [(f'B__{case}', {'rows': rows, 'formats': {k: fmt for k in MEASURES}}, 'light', 'narrow')
            for case, (rows, fmt) in MATRIX.items()]
    res = {s: render_side(s, jobs) for s in SIDES}
    ok = 0
    measured = {}
    for case in MATRIX:
        n = f'B__{case}'
        a, b = res['shipped'][n], res['head'][n]
        if a[2] or b[2] or a[0] is None or b[0] is None:
            print(f'FORMAT B {case}: render finding shipped {a[2]} head {b[2]}')
            continue
        ta, tb = Counter(texts_of(a[0])), Counter(texts_of(b[0]))
        head_only, shipped_only = sorted((tb - ta).elements()), sorted((ta - tb).elements())
        measured[case] = {'head_only': head_only, 'shipped_only': shipped_only}
        reg = DELTAS.get(case)
        if not head_only and not shipped_only:
            good = reg is None and a[0] == b[0] and a[1] == b[1]
            why = 'identical' if good else ('registered delta did not occur' if reg else 'geometry differs with the same texts')
        else:
            good = reg is not None and sorted(reg[2]) == head_only and sorted(reg[3]) == shipped_only
            why = f'{reg[0]}: {reg[1]}' if good else f'UNREGISTERED head-only {head_only[:6]} shipped-only {shipped_only[:6]}'
        print(f'FORMAT B {case} ({MATRIX[case][1]}): {"ok" if good else "FAIL"} {why}')
        ok += good
    (OUT / 'format-check').mkdir(parents=True, exist_ok=True)
    (OUT / 'format-check' / 'part-b.json').write_text(json.dumps(measured, indent=1) + '\n')
    return ok, len(MATRIX)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--part', default='AB')
    args = ap.parse_args()
    for s, p in SIDES.items():
        if not p.exists():
            print(f'FORMAT CHECK: {s} bundle missing {p} (HARNESS ERROR)')
            sys.exit(2)
    fixtures = render.load_fixtures()
    a = part_a(fixtures) if 'A' in args.part else (0, 0)
    b = part_b() if 'B' in args.part else (0, 0)
    print(f'FORMAT CHECK: A {a[0]}/{a[1]} formats identical, B {b[0]}/{b[1]} cases as registered')
    sys.exit(0 if a[0] == a[1] and b[0] == b[1] else 1)


if __name__ == '__main__':
    main()
