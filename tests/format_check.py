#!/usr/bin/env python3
"""FORMAT CHECK (fix round 7, step 0). src/shared/numberFormat.ts was copied from _shared (quoted text printed, a quoted
percent sign is text, huge finite percentages print digits, a text-only zero section prints its text). With ABC off
(the certified Time breakdown mode) the head package is compared with the shipped 1.1.0.15 package:

  A  formats with NO quoted or escaped text: the 108 legacy cases (tests/fixtures.json matrix) with every measure in each
     format must stay DOM + PNG identical to the shipped package, format by format, except a case whose only
     difference is the approved HUGE_PERCENT class (the "extreme" fixture's 1e308 and MAX at a percent format:
     digits where ∞ was, and the comparison note that no longer fits beside them; huge_percent_only).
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
import re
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
DELTAS = {
    'quoted-percent': ('QUOTED_PERCENT', 'A format with a quoted percent sign, such as 0.0"%", prints the value as it is (2.5 reads '
                       '2.5%), as Power BI does; it was multiplied by 100 (250.0%).',
                       ["2.0%", "2.5%min", "3.0%min", "4.0%", "4.7% min", "5.6% min", "6.0%", "7.6% min", "At scene 3.5%min", "At scene 4.0%min"],
                       ["200.0%", "250.0%min", "300.0%min", "350.0%min", "400.0%", "400.0%min", "473.0% min", "560.0% min", "600.0%", "762.0% min"]),
    'quoted-unit': ('QUOTED_TEXT', 'Quoted text in a format, such as 0.0" kg", is printed with the value (2.5 kg), as Power BI '
                    'does; it was dropped (2.5). The wider axis labels show every other tick (0, 2, 4, 6 kg).',
                    ["0.0 kg", "2.0 kg", "2.5 kgmin", "3.0 kgmin", "3.5 kgmin", "4.0 kg", "4.7 kg min", "5.6 kg min", "6.0 kg", "7.6 kg min", "At scene 4.0 kgmin"],
                    ["0.0", "1.0", "1.8min", "2.0", "2.5min", "3.0", "4.0", "4.7 min", "5.0", "5.6 min", "6.0", "7.0", "7.6 min", "At scene 3.0min", "At scene 3.5min", "At scene 4.0min"]),
    # a 1e308 amount at 0.0%: 310 digits, shortened with an ellipsis on the bar (in full in its hover text)
    'huge-percent': ('HUGE_PERCENT', 'A huge finite percentage prints its digits (shortened with an ellipsis, in full in the '
                     'hover text), as Power BI does; it read \u221e%. The labels that no longer fit beside it are left out, as for '
                     'any long value: the comparison note (baseline, \u221250%) and the axis ticks, which read \u221e%.',
                     ['1' + '0' * 310 + '.0% min', '1' + '0' * 47 + '\u2026', '5' + '0' * 309 + '.0% min', '5' + '0' * 47 + '\u2026'],
                     ["Dispatch ∞%min", "Dispatch ∞%min", "baseline", "−50%", "∞%", "∞%", "∞%", "∞%", "∞%", "∞% min", "∞% min"]),
    'sections': ('TEXT_ZERO_SECTION', 'A format whose zero section is text, such as $#,##0;($#,##0);"-", prints that text for '
                 'zero (-), as Power BI does; it printed 0.',
                 ["-"],
                 ["0"]),
}


CLASSES = {'QUOTED_TEXT', 'QUOTED_PERCENT', 'HUGE_PERCENT', 'TEXT_ZERO_SECTION'}
assert all(v[0] in CLASSES for v in DELTAS.values()), 'a registered delta outside the four approved classes'


HUGE_DIGITS = re.compile(r'^\d{20,}')          # a huge finite percentage printed in digits (head; shortened on a tiny card)
DROPPED_BESIDE = re.compile(r'^(baseline|[+\u2212]\d+%)$')   # the comparison note that no longer fits beside it


def huge_percent_only(shipped_dom, head_dom):
    """A: the approved HUGE_PERCENT class applies to unquoted percent formats too (1e308 at 0.0% read \u221e%). A legacy
    case may differ only by that: every head-only text is a digit run, every shipped-only text carries \u221e or is the
    comparison note dropped beside the long label."""
    ta, tb = Counter(texts_of(shipped_dom)), Counter(texts_of(head_dom))
    head_only, shipped_only = list((tb - ta).elements()), list((ta - tb).elements())
    return bool(head_only) and all(HUGE_DIGITS.match(t) for t in head_only) and \
        all('\u221e' in t or DROPPED_BESIDE.match(t) for t in shipped_only)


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
        same, huge, diff, findings = 0, [], [], []
        for n in mine:
            a, b = res['shipped'][n], res['head'][n]
            if a[2] or b[2]:
                findings.append(n)
            if a[0] is not None and a[0] == b[0] and a[1] == b[1]:
                same += 1
            elif a[0] is not None and b[0] is not None and huge_percent_only(a[0], b[0]):
                huge.append(n)
            else:
                diff.append(n)
        print(f'FORMAT A {fmt!r}: {same}/{len(mine)} identical to the shipped package (DOM + PNG; render findings '
              f'{len(findings)}); HUGE_PERCENT only {len(huge)} {sorted({h.split("__")[1] for h in huge})}; other differences {len(diff)}')
        for n in (diff + findings)[:5]:
            print('  DIFFERS' if n in diff else '  FINDING', n)
        ok_formats += (not diff and not findings)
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
    print(f'FORMAT CHECK: A {a[0]}/{a[1]} formats identical or HUGE_PERCENT only, B {b[0]}/{b[1]} cases as registered')
    sys.exit(0 if a[0] == a[1] and b[0] == b[1] else 1)


if __name__ == '__main__':
    main()
