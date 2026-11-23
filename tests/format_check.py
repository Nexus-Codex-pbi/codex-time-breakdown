#!/usr/bin/env python3
"""FORMAT CHECK (fix round 7, step 0; fix round 8 T1: numberFormat.ts 9109c824, the classes NO_GROUPING_COMMA,
SIGNIFICANT_DIGITS (Part A, tests/copy_classes.py), SCALE_COMMA, BINARY_ROUNDING, NAMED_FORMAT (Part B matrix)). src/shared/numberFormat.ts was copied from _shared (quoted text printed, a quoted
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
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from copy_classes import legacy_classes  # noqa: E402

OUT = Path(os.environ.get('TB_OUT', '/tmp/tb-abc-harness'))
FOLD_A = json.loads((Path(__file__).resolve().parent / 'baselines' / 'fold_rerecorded.json').read_text())['formatA']
SIDES = {'shipped': OUT / 'packaged-shipped' / 'bundle' / 'visual.js', 'head': OUT / 'packaged' / 'bundle' / 'visual.js'}
MEASURES = ('s1', 's2', 's3', 'total', 'total2')

# A: no quoted or escaped text anywhere in the format
PLAIN_FORMATS = ['0.00', '#,0.0', '0.0%', '$#,0.00', '#,0;(#,0)', '0.0%;-0.0%;0.0%']

# B: the matrix. rows are Time breakdown rows (category + segments + Total)
BASE_ROWS = [{'category': 'Battery Not Available', 's1': 1.12, 's2': 2.5, 's3': 4.0, 'total': 7.62},
             {'category': 'Battery Sold', 's1': 0.8, 's2': 1.8, 's3': 3.0, 'total': 5.6},
             {'category': 'Battery Swapped', 's1': 1.23, 's2': 0, 's3': 3.5, 'total': 4.73}]
HUGE_ROWS = [{'category': 'Depot A', 's1': 1e308, 'total': 1e308}, {'category': 'Depot B', 's1': 5e307, 'total': 5e307}]
BIG_ROWS = [{'category': 'Depot A', 's1': 1234.5, 's2': 2500, 's3': 4000.25, 'total': 7734.75},
            {'category': 'Depot B', 's1': 980, 's2': 1500.5, 's3': 2250, 'total': 4730.5}]
SCALE_ROWS = [{'category': 'Depot A', 's1': 1234567, 's2': 2500000, 's3': 4000250, 'total': 7734817},
              {'category': 'Depot B', 's1': 980000, 's2': 1500500, 's3': 2250000, 'total': 4730500}]
PCT_ROWS = [{'category': 'Depot A', 's1': 0.1235, 's2': 0.0045, 's3': 0.2, 'total': 0.328},
            {'category': 'Depot B', 's1': 0.0625, 's2': 0.1, 's3': 0.0125, 'total': 0.175}]
NEGZERO_ROWS = [{'category': 'Depot A', 's1': 1.5, 's2': -0.0001, 's3': 2, 'total': 3.4999},
                {'category': 'Depot B', 's1': 1, 's2': 0.5, 's3': 1.25, 'total': 2.75}]
MATRIX = {
    'plain': (BASE_ROWS, '0.00'),
    'currency': (BASE_ROWS, '$#,0.00'),
    'active-percent': (BASE_ROWS, '0.0%'),
    'quoted-percent': (BASE_ROWS, '0.0"%"'),
    'quoted-unit': (BASE_ROWS, '0.0" kg"'),
    'huge-percent': (HUGE_ROWS, '0.0%'),
    'sections': (BASE_ROWS, '$#,##0;($#,##0);"-"'),
    # fix round 8 (T1, numberFormat.ts 9109c824): one case per class of the copy's changes
    'no-format': (BIG_ROWS, None),
    'grouping-none': (BIG_ROWS, '0.00'),
    'grouping-comma': (BIG_ROWS, '#,0.00'),
    'grouping-literal': (BIG_ROWS, '$0.00'),
    'grouping-sections': (BIG_ROWS, '0;(0)'),
    'scale-comma': (SCALE_ROWS, '#,0.0,"K"'),
    'scale-comma-millions': (SCALE_ROWS, '#,0.0,,"M"'),
    'percent-rounding': (PCT_ROWS, '0.0%'),
    'negative-zero': (NEGZERO_ROWS, '0.0'),
    'standard-N': (BIG_ROWS, 'N'),
    'standard-F': (BIG_ROWS, 'F'),
    'standard-C': (BIG_ROWS, 'C'),
    'standard-General': (BIG_ROWS, 'General Number'),
    'standard-Fixed': (BIG_ROWS, 'Fixed'),
    'standard-Standard': (BIG_ROWS, 'Standard'),
    'standard-Percent': (PCT_ROWS, 'Percent'),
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
    # fix round 8 (T1): numberFormat.ts 9109c824, measured 2026-11-22 (head 2711167 vs shipped 1.1.0.15, ABC off, narrow light,
    # identical lists in quirks and standards mode). Classes: NO_GROUPING_COMMA, SCALE_COMMA, BINARY_ROUNDING, NAMED_FORMAT.
    # Lists re-measured at ff826cb (fix round 8 T2 routes axis ticks through the shared formatter, so the ticks of a
    # value with no format string lose the separator too; the 2711167 measurement predates T2).
    'no-format': ('NO_GROUPING_COMMA', 'A value with no format string prints no thousands separator (4730.5), as Power BI does; it printed one (4,730.5). The axis ticks follow the labels.',
                 ["1000", "2250min", "2500min", "3000", "4000.25min", "4730.5 min", "5000", "7000", "7734.75 min"],
                 ["1,000", "2,250min", "2,500min", "3,000", "4,000.25min", "4,730.5 min", "5,000", "7,000", "7,734.75 min"]),
    'grouping-none': ('NO_GROUPING_COMMA', 'A format with no grouping comma, such as 0.00, prints no thousands separator (4730.50), as Power BI does; it printed one (4,730.50). Formats with a grouping comma (#,0.00) are unchanged. The axis ticks follow the narrower labels.',
                     ["2000.00", "4000.00", "4000.25min", "4730.50 min", "6000.00", "7734.75 min"],
                     ["2,000.00", "4,000.00", "4,000.25min", "4,730.50 min", "6,000.00", "7,734.75 min"]),
    'grouping-literal': ('NO_GROUPING_COMMA', 'A format with literal text and no grouping comma, such as $0.00, prints no thousands separator ($4730.50), as Power BI does; it printed one ($4,730.50). The axis ticks follow the narrower labels.',
                        ["$3000.00", "$4000.25min", "$4730.50 min", "$5000.00", "$7000.00", "$7734.75 min"],
                        ["$3,000.00", "$4,000.25min", "$4,730.50 min", "$6,000.00", "$7,734.75 min"]),
    'grouping-sections': ('NO_GROUPING_COMMA', 'A sectioned format with no grouping comma, such as 0;(0), prints no thousands separator (4731), as Power BI does; it printed one (4,731).',
                         ["1000", "2250min", "2500min", "3000", "4731 min", "5000", "7000", "7735 min", "At scene 4000min"],
                         ["1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'scale-comma': ('SCALE_COMMA', 'A format with a scaling comma before quoted text, such as #,0.0,"K", prints what Power BI\'s own formatter prints for it (7,734,817.0,K); it printed the value without the text (7,734,817.0). Power BI Desktop is the reference for this class.',
                   ["0.0,K", "3,000,000.0,K", "4,730,500.0,K min", "7,000,000.0,K", "7,734,817.0,K min"],
                   ["0.0", "3,000,000.0", "4,000,250.0min", "4,730,500.0 min", "6,000,000.0", "7,734,817.0 min"]),
    'scale-comma-millions': ('SCALE_COMMA', 'A format with two scaling commas before quoted text, such as #,0.0,,"M", prints what Power BI\'s own formatter prints for it (7,734,817.0,,M); it printed the value without the text (7,734,817.0). Power BI Desktop is the reference for this class.',
                            ["0.0,,M", "4,000,000.0,,M", "4,730,500.0,,M min", "7,734,817.0,,M min"],
                            ["0.0", "3,000,000.0", "4,000,250.0min", "4,730,500.0 min", "6,000,000.0", "7,734,817.0 min"]),
    'percent-rounding': ('BINARY_ROUNDING', 'A value that sits just below a rounding half in binary, such as 0.1235 at 0.0%, rounds as Power BI rounds it (12.3%); it rounded up (12.4%).',
                        ["12.3%min"],
                        ["12.4%min"]),
    'standard-N': ('NAMED_FORMAT', 'A .NET standard format N prints two decimals with separators (4,730.50), as Power BI does; it printed a whole number (4,731).',
                  ["0.00", "2,000.00", "4,000.00", "4,000.25min", "4,730.50 min", "6,000.00", "7,734.75 min"],
                  ["0", "1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-F': ('NAMED_FORMAT', 'A .NET standard format F prints two decimals with no separator (4730.50), as Power BI does; it printed a whole number with a separator (4,731).',
                  ["0.00", "2000.00", "4000.00", "4000.25min", "4730.50 min", "6000.00", "7734.75 min"],
                  ["0", "1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-C': ('NAMED_FORMAT', 'A .NET standard format C prints currency with two decimals ($4,730.50), as Power BI does; it printed a whole number (4,731).',
                  ["$0.00", "$3,000.00", "$4,000.25min", "$4,730.50 min", "$6,000.00", "$7,734.75 min"],
                  ["0", "1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-General': ('NAMED_FORMAT', 'The named format General Number prints the value with no thousands separator (4730.5), as Power BI does; it printed a rounded whole number with a separator (4,731).',
                        ["1000", "2250min", "2500min", "3000", "4000.25min", "4730.5 min", "5000", "7000", "7734.75 min"],
                        ["1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-Fixed': ('NAMED_FORMAT', 'The named format Fixed prints what the shared formatter prints for it (4730.5); it printed a rounded whole number with a separator (4,731). Power BI Desktop is the reference for this class.',
                      ["1000", "2250min", "2500min", "3000", "4000.25min", "4730.5 min", "5000", "7000", "7734.75 min"],
                      ["1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-Standard': ('NAMED_FORMAT', 'The named format Standard prints what the shared formatter prints for it (4730.5); it printed a rounded whole number with a separator (4,731). Power BI Desktop is the reference for this class.',
                         ["1000", "2250min", "2500min", "3000", "4000.25min", "4730.5 min", "5000", "7000", "7734.75 min"],
                         ["1,000", "2,250min", "2,500min", "3,000", "4,731 min", "5,000", "7,000", "7,735 min", "At scene 4,000min"]),
    'standard-Percent': ('NAMED_FORMAT', 'The named format Percent prints what the shared formatter prints for it (0.175); it printed 0. Power BI Desktop is the reference for this class.',
                        ["0.05", "0.1", "0.123min", "0.15", "0.175 min", "0.1min", "0.2", "0.25", "0.3", "0.328 min", "At scene 0.2min"],
                        ["0", "0", "0", "0", "0", "0", "0 min", "0 min", "0min", "At scene 0min", "Dispatch 0min", "Travel 0min"]),
}


CLASSES = {'QUOTED_TEXT', 'QUOTED_PERCENT', 'HUGE_PERCENT', 'TEXT_ZERO_SECTION',
           # fix round 8 (T1; owner 2026-11-21: grouping only where the format has a grouping comma, scale commas as Power BI)
           'NO_GROUPING_COMMA', 'SIGNIFICANT_DIGITS', 'SCALE_COMMA', 'BINARY_ROUNDING', 'NAMED_FORMAT'}
assert all(v[0] in CLASSES for v in DELTAS.values()), 'a registered delta outside the approved classes'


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
        same, huge, named, diff, findings, fold = 0, [], {}, [], [], []
        for n in mine:
            a, b = res['shipped'][n], res['head'][n]
            if a[2] or b[2]:
                findings.append(n)
            if n in FOLD_A:
                # round 4 (coordinator ruling): the 9ad7f2c "N more" fold moved this case on purpose; it compares with
                # its re-recorded head reference (tests/baselines/fold_rerecorded.json), not the shipped package
                if b[0] is not None and hashlib.sha256(b[0].encode()).hexdigest() == FOLD_A[n]['dom'] and b[1] == FOLD_A[n]['png']:
                    fold.append(n)
                else:
                    diff.append(n)
            elif a[0] is not None and a[0] == b[0] and a[1] == b[1]:
                same += 1
            elif a[0] is not None and b[0] is not None and huge_percent_only(a[0], b[0]):
                huge.append(n)
            elif a[0] is not None and b[0] is not None and legacy_classes(n.split('__', 1)[1], a[0], b[0]):
                named[n] = '+'.join(legacy_classes(n.split('__', 1)[1], a[0], b[0]))
            else:
                diff.append(n)
        print(f'FORMAT A {fmt!r}: {same}/{len(mine)} identical to the shipped package (DOM + PNG; render findings '
              f'{len(findings)}); HUGE_PERCENT only {len(huge)} {sorted({h.split("__")[1] for h in huge})}; '
              f'named classes only {len(named)} {sorted({(k.split("__")[1], v) for k, v in named.items()})}; '
              f'"N more" fold == re-recorded {len(fold)}; other differences {len(diff)}')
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
    print(f'FORMAT CHECK: A {a[0]}/{a[1]} formats identical or named classes only, B {b[0]}/{b[1]} cases as registered')
    sys.exit(0 if a[0] == a[1] and b[0] == b[1] else 1)


if __name__ == '__main__':
    main()
