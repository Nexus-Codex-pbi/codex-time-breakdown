#!/usr/bin/env python3
"""Fix round 7 named cases (ABC mode): independent review 7 at 96cc35a. Each case was run red against 96cc35a before
its fix (tests/README.md, fix round 7).

  M01 F1  a quoted percent sign is text (0.0"%" prints 1.23 as "1.2%", never "123.0%"); a huge finite amount at 0.0%
          prints digits, never "∞" (tooltips, accessible names, visible text; both page modes)
  M02 F2  a larger card never shows fewer individual category readings: one card resized in 2 px steps (Rows: widths
          90..400 along five heights, heights 60..300 along five widths; Twin/Split: the 185 px and 164 px lines) (Rows, Twin, Split; title on/off; padding 0/16/32; 3/7/19 rows; both page modes)
  M03 F3  when a share shows as the bound "<0.1%", the exact figures beside it sum to at most 99.9% (row, tooltip and
          accessible name agree); property test over review 7's biased corpus and 200,000 random sets
  M04 F4  a positive value never prints as a zero share or a zero multiple, even when value / max underflows
          (totals 1e300 and 1e-100), and the dominant share is not an unqualified 100%
  M05 F5  a positive amount the model format rounds to zero shows its first significant digit or a truthful bound
  M06 F6  Twin never draws part of a figure sideways at 90x60 (review 7's matrix at that size, both page modes)
  M07 F7  a blank-Totals card 40..60 px tall: no outer or ABC-layer scrollbar; the message is visible, the title
          yields to it (and is then kept in the hover text and the accessible name)
  M08 F8  a scrolling detail viewport shows whole text lines at its first and last rest positions (real scrollbars)

  python3 tests/fix7_tests.py [--only M01] [--json OUT]
TB_WORKERS bounds the Chrome pools of M02, M06 and M08 (f4.worker_count()); TB_WORKERS=1 keeps the run at two.
"""
import argparse
import json
import os
import random
import re
import sys
import time
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
import fix4_tests as f4  # noqa: E402
import fix5_tests as f5  # noqa: E402
import fix6_tests as f6  # noqa: E402
from abc_fixtures import abc_objects  # noqa: E402

check, Fail, healthy = at.check, at.Fail, at.healthy
STR = render.strings()
CASES = []
FAILFAST = os.environ.get('TB_FAILFAST') == '1'


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


@contextmanager
def page_mode(standards):
    saved = os.environ.get('TB_DOCTYPE')
    os.environ['TB_DOCTYPE'] = '1' if standards else '0'
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop('TB_DOCTYPE', None)
        else:
            os.environ['TB_DOCTYPE'] = saved


MODES = (False, True)


def mode_name(standards):
    return 'standards' if standards else 'quirks'


def bays(n):
    """Review 7's Bay data: Bay 0 = 8, Bay 1 = 39, Bay 2 = 70, ..."""
    return [{'category': f'Bay {i}', 'total': ((i * 31 + 7) % 149) + 1} for i in range(n)]


def review7_objects(style, pad, title, theme='light', font=None):
    """Review 7's matrix objects: 'dark' is an opaque #1b1f2a background on a light page."""
    o = f4.objects_for(style, title, None if pad is None else (pad, pad, pad, pad))
    if theme == 'dark':
        o['background'] = {'backgroundColor': {'solid': {'color': '#1b1f2a'}}, 'transparency': 0}
    if font:
        o['timeBreakdownStyle'] = {'categoryFontSize': font}
    return o


def readouts(rig, marks):
    """Every visible text, accessible name and focus tooltip value of the mounted ABC card."""
    texts = [rig.page.locator('.tb-abc-layer').inner_text()] + rig.page.evaluate(f5.ACCESSIBLE_JS)
    tips = f5.tooltips(rig, marks)
    for _, items in tips:
        texts += [f'{k}: {v}' for k, v in items]
    return texts, tips


# ─── M01 F1: quoted percent and huge percent ─────────────────────────

@case('M01', 'a quoted percent is text (0.0"%": 1.23 reads "1.2%"); a huge finite amount at 0.0% prints digits, never "∞"')
def m01(rig):
    tip_value = STR['Abc_Tip_Value']
    seen = []
    for standards in MODES:
        with page_mode(standards):
            rows = [{'category': 'Pier', 'total': 1.12}, {'category': 'Quay', 'total': 1.23}]
            p = rig.mount(rows, abc_objects('rows'), vp=(800, 500), formats={'total': '0.0"%"'})
            healthy(p)
            texts, tips = readouts(rig, p['marks'])
            quay = [dict(items).get(tip_value) for m, items in tips if m['data'].get('abcName') == 'Quay']
            label = next((m['label'] for m in p['marks'] if m['data'].get('abcName') == 'Quay' and m['label']), '')
            where = f'{mode_name(standards)} 0.0"%"'
            check(quay == ['1.2%'], f'{where}: Quay tooltip value {quay}, want ["1.2%"] (1.23 with a quoted percent sign)')
            check(f'{tip_value} 1.2%' in label, f'{where}: Quay accessible name {label!r} lacks "{tip_value} 1.2%"')
            check(not any('123.0%' in t or '112.0%' in t for t in texts), f'{where}: an amount reads x100: {[t for t in texts if "123.0%" in t][:2]}')
            rows = [{'category': 'Pier', 'total': 1e308}, {'category': 'Quay', 'total': 1e308}]
            p = rig.mount(rows, abc_objects('rows'), vp=(800, 500), formats={'total': '0.0%'})
            healthy(p)
            texts, tips = readouts(rig, p['marks'])
            where = f'{mode_name(standards)} 1e308 at 0.0%'
            check(not any('∞' in t for t in texts), f'{where}: infinity shown: {[t for t in texts if "∞" in t][:2]}')
            vals = sorted({dict(items).get(tip_value) for m, items in tips if m['data'].get('abcKind') == 'item'})
            want = '1' + '0' * 310 + '.0%'
            check(vals == [want], f'{where}: item values {[v[:24] + "…" if v else v for v in vals]}, want 1 then 310 zeros ".0%"')
            seen.append(f'{mode_name(standards)}: Quay {quay[0]}, 1e308 {vals[0][:8]}…({len(vals[0])} chars)')
    return '; '.join(seen)


# ─── M02 F2: readings never fall as the card grows ───────────────────

READINGS = "() => document.querySelectorAll('.tb-abc-mark[data-abc-kind=\"item\"][tabindex=\"0\"]').length"
# one mounted card resized step by step (an update with a new viewport, as Power BI resizes); update() lays out
# synchronously, so each count is read after its own update
SWEEP_JS = r'''(sizes) => { const out = [];
  for (const [w, h] of sizes) { TBH.updateVisual('host', {width: w, height: h});
    out.push(document.querySelectorAll('.tb-abc-mark[data-abc-kind="item"][tabindex="0"]').length); }
  return out; }'''
W_STEPS = list(range(90, 401, 2))
H_STEPS = list(range(60, 301, 2))
# Five lines each way (measured 2026-11-20: ~0.11 s an update for 19 rows, so the 8 + 9 lines first written, 2337 updates a
# configuration, were ~7 hours a run on two Chrome instances; 5 + 5 lines are 1385 updates). The lines cross the review's
# 160..164 x 185 step and the heights where Rows folds; every step along each line is 2 px.
H_LINES = (100, 150, 185, 220, 300)
W_LINES = (110, 150, 164, 250, 400)
M02_CONFIGS = [(style, title, pad, n, standards) for standards in MODES for style in ('rows', 'twin', 'split')
               for title in (False, True) for pad in (0, 16, 32) for n in (3, 7, 19)]


def m02_lines(style='rows'):
    """Rows: five widths and five heights. Twin and Split draw no individual category rows (only Rows registers item
    marks), so they sweep the review's 185 px height and 164 px width only, and the case fails if either ever shows an
    individual reading (it would then need the Rows lines). Measured 2026-11-20: Twin and Split at the full lines took
    ~2.5 min a configuration, which put a run past four hours."""
    hs, ws = (H_LINES, W_LINES) if style == 'rows' else ((185,), (164,))
    for h in hs:
        yield f'w@h{h}', [(w, h) for w in W_STEPS]
    for w in ws:
        yield f'h@w{w}', [(w, h) for h in H_STEPS]


def _m02_chunk(chunk):
    out = {}
    stop = render.OUT_ROOT / 'fix7-m02-failfast'
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        rig = at.Rig(browser, render.OUT_ROOT / 'bundle' / 'visual.js')
        for idx, (style, title, pad, n, standards) in chunk:
            if FAILFAST and stop.exists():
                break
            res = {}
            with page_mode(standards):
                try:
                    p = rig.mount(bays(n), review7_objects(style, pad, title), vp=(400, 300))
                    healthy(p)
                    for name, sizes in m02_lines(style):
                        res[name] = rig.page.evaluate(SWEEP_JS, sizes)
                    # resize == fresh mount: spot check 6 sizes per configuration
                    rnd = random.Random(idx)
                    spots = []
                    for _ in range(6):
                        w, h = rnd.choice(W_STEPS), rnd.choice(H_STEPS)
                        rig.page.evaluate('s => TBH.updateVisual("host", {width: s[0], height: s[1]})', [w, h])
                        resized = rig.page.evaluate(READINGS)
                        p2 = rig.mount(bays(n), review7_objects(style, pad, title), vp=(w, h))
                        healthy(p2)
                        spots.append((w, h, resized, rig.page.evaluate(READINGS)))
                        rig.mount(bays(n), review7_objects(style, pad, title), vp=(400, 300))
                    res['spots'] = spots
                except Exception as e:  # reported by the case, never skipped
                    res = {'error': f'{type(e).__name__}: {e}'}
                finally:
                    rig.close()
            out[idx] = res
            with open(render.OUT_ROOT / 'fix7-m02-progress.txt', 'a') as fh:  # one line per finished configuration
                fh.write(f'{idx} {style} {title} {pad} {n} {standards} falls {len(m02_falls(res, style)) if "error" not in res else "error"}\n')
            if 'error' not in res:  # TB_M02_RESUME=1 picks the run up from here (fix7_tests.py m02)
                with open(render.OUT_ROOT / 'fix7-m02-results.jsonl', 'a') as fh:
                    fh.write(json.dumps({'idx': idx, 'res': res}) + '\n')
            if FAILFAST and ('error' in res or m02_falls(res, style)):
                stop.write_text(str(idx) + '\n')
                break
        browser.close()
    return out


def m02_falls(res, style='rows'):
    falls = []
    for name, sizes in m02_lines(style):
        counts = res.get(name, [])
        for i in range(1, len(counts)):
            if counts[i] < counts[i - 1]:
                falls.append((name, sizes[i - 1], sizes[i], counts[i - 1], counts[i]))
    return falls


@case('M02', 'a larger card never shows fewer individual category readings: 2 px width and height sweeps 90x60..400x300, '
             'Rows/Twin/Split, title on/off, padding 0/16/32, 3/7/19 rows, both page modes')
def m02(rig):
    from multiprocessing import get_context
    results = render.OUT_ROOT / 'fix7-m02-results.jsonl'
    done = {}
    if os.environ.get('TB_M02_RESUME') == '1' and results.exists():  # finished configurations of an interrupted run
        for line in results.read_text().splitlines():
            rec = json.loads(line)
            done[rec['idx']] = rec['res']
    else:
        results.unlink(missing_ok=True)
        (render.OUT_ROOT / 'fix7-m02-progress.txt').unlink(missing_ok=True)
    jobs = [j for j in enumerate(M02_CONFIGS) if j[0] not in done]
    (render.OUT_ROOT / 'fix7-m02-failfast').unlink(missing_ok=True)
    workers = f4.worker_count()
    by = dict(done)
    if jobs:
        with get_context('spawn').Pool(workers) as pool:
            parts = pool.map(_m02_chunk, [c for c in (jobs[i::workers] for i in range(workers)) if c])
        for part in parts:
            by.update(part)
    falls, steps, spot_bad, by_style, nonzero = [], 0, [], {}, {}
    for idx in sorted(by):
        style, title, pad, n, standards = M02_CONFIGS[idx]
        res = by[idx]
        tag = f'{style} {mode_name(standards)} title {title} pad {pad} rows {n}'
        if 'error' in res:
            raise RuntimeError(f'{tag}: {res["error"]}')
        for name, _ in m02_lines(style):
            steps += max(0, len(res[name]) - 1)
            nonzero[style] = nonzero.get(style, 0) + sum(1 for c in res[name] if c)
        f = m02_falls(res, style)
        by_style[style] = by_style.get(style, 0) + len(f)
        falls += [f'{tag} {nm} {a[0]}x{a[1]}->{b[0]}x{b[1]}: {x}->{y}' for nm, a, b, x, y in f]
        spot_bad += [f'{tag} {w}x{h}: resized {r} fresh {fr}' for w, h, r, fr in res['spots'] if r != fr]
    (render.OUT_ROOT / 'fix7-m02.json').write_text(json.dumps({'falls': falls, 'spot_bad': spot_bad}) + '\n')
    check(not spot_bad, f'{len(spot_bad)} resized cards differ from a fresh mount: {spot_bad[:3]}')
    check(not nonzero.get('twin') and not nonzero.get('split'),
          f'Twin or Split shows individual readings ({nonzero}): sweep them on the Rows lines')
    check(not falls, f'{len(falls)} of {steps} growing steps lose readings (by style {by_style}); first: {falls[:4]}')
    return (f'{len(by)} configurations, {steps} growing steps: readings never fall (falls by style {by_style}); '
            f'sizes with >0 individual readings by style {nonzero}; {sum(len(by[i]["spots"]) for i in by)} resize spot checks == fresh mount')


# ─── M03 F3: shown shares and a positive tail ────────────────────────

def biased_corpus():
    """Review 7's exact-oracle corpus (oracle.py): stress sets on both sides of 0.05%, 0.1%, 99.95% and 100%."""
    sets = [[800000, 199999, 1], [79970, 19970, 60], [1, 1, 1], [0, 0], [1, 0]]
    sets += [[int(1e8) - t, t, 0] for t in [0, 1, 49999, 50000, 50001, 99999, 100000, 100001, 99949999, 99950000,
                                             99950001, 99999999, 100000000]]
    sets.append([1] * 30000)
    r = random.Random(93)
    for _ in range(1800):
        sets.append([r.randint(0, 1000000) for _ in range(r.randrange(2, 24))] + [r.randrange(0, 600)])
    return sets


def set_problems(values, labels):
    """Each label truthful (f5.truthful against an exact Fraction share) and, when any label is a "<0.1%" bound, the
    exact figures shown beside it sum to at most 99.9."""
    total = sum(Fraction(v) for v in values)
    probs, exact_sum, bound = [], Fraction(0), False
    for v, lab in zip(values, labels):
        ex = f5.exact_pct(v, total) if total else Fraction(0)
        if not f5.truthful(lab, ex):
            probs.append(f'{lab} for exact {float(ex):.6f}%')
        if lab == '<0.1%':
            bound = True
        elif re.fullmatch(r'\d+(\.\d)?%', lab):
            exact_sum += Fraction(lab.rstrip('%'))
    if bound and exact_sum > Fraction(999, 10):
        probs.append(f'figures beside "<0.1%" sum to {float(exact_sum)}')
    return probs


def pctset_corpus(sets, chunk=2000):
    bad, n = [], 0
    for i in range(0, len(sets), chunk):
        part = sets[i:i + chunk]
        got = at.pure([{'fn': 'pctSet', 'args': [s]} for s in part])
        for s, labels in zip(part, got):
            n += 1
            probs = set_problems(s, labels) if sum(s) > 0 else ([] if all(x == '0%' for x in labels) else ['zero set'])
            if probs:
                bad.append((s if len(s) < 8 else s[:6] + ['…'], labels[:6], probs[0]))
    return n, bad


M03_ROWS = [[800000, 199999, 1], [79970, 19970, 60]]


@case('M03', 'when a share reads "<0.1%", the exact figures beside it sum to at most 99.9% (rows, tooltips, accessible names); '
             'review 7 biased corpus and 200,000 random sets')
def m03(rig):
    tip_share = STR['Abc_Tip_ShareOfValue']
    seen = []
    for values in M03_ROWS:
        rows = [{'category': f'Lot {i}', 'total': v} for i, v in enumerate(values)]
        for standards in MODES:
            with page_mode(standards):
                p = rig.mount(rows, abc_objects('rows'), vp=(800, 500))
                healthy(p)
                where = f'{values} {mode_name(standards)}'
                shown = rig.page.evaluate('''() => Array.from(document.querySelectorAll('.tb-abc-row[data-abc-kind="item"]'))
                    .map(r => r.querySelectorAll('.tb-abc-num')[0].textContent)''')
                _, tips = readouts(rig, p['marks'])
                tipd = [dict(items).get(tip_share) for m, items in tips if m['data'].get('abcKind') == 'item']
                aria = [re.search(re.escape(tip_share) + r' ([^,]+)', m['label'] or '').group(1) for m in p['marks']
                        if m['data'].get('abcKind') == 'item']
                check(shown == tipd == aria, f'{where}: row {shown}, tooltip {tipd}, accessible {aria} differ')
                probs = set_problems(values, shown)
                check(not probs, f'{where}: shown {shown}: {probs}')
                seen.append(f'{values[:3]} {mode_name(standards)[0]} {shown}')
    n, bad = pctset_corpus(biased_corpus())
    check(not bad, f'review 7 corpus: {len(bad)}/{n} sets fail; first {bad[:3]}')
    rnd = random.Random(707)
    sets = []
    for _ in range(200000):
        k = rnd.randrange(2, 9)
        kind = rnd.random()
        if kind < 0.4:   # a dominant share and small tails, the band the bounds live in
            s = [rnd.randint(10 ** 6, 10 ** 7)] + [rnd.randint(0, 2000) for _ in range(k - 1)]
        elif kind < 0.7:
            s = [rnd.randint(0, 1000) for _ in range(k)]
        else:
            s = [rnd.randint(0, 10 ** 6) for _ in range(k - 1)] + [rnd.randint(0, 900)]
        sets.append(s)
    n2, bad2 = pctset_corpus(sets, chunk=20000)
    check(not bad2, f'random: {len(bad2)}/{n2} sets fail; first {bad2[:3]}')
    return f'{"; ".join(seen)}; review 7 corpus {n} sets and {n2} random sets: every label truthful, figures beside a bound <= 99.9'


# ─── M04 F4: underflowing shares ─────────────────────────────────────

ZERO_SHARE = re.compile(r'(?<![\d.<>])0(?:\.0+)?%')


@case('M04', 'a positive value never prints as a zero share or zero multiple when value / max underflows (1e300 and 1e-100)')
def m04(rig):
    rows = [{'category': 'Main', 'total': 1e300}, {'category': 'Tail', 'total': 1e-100}]
    seen = []
    for style in ('rows', 'twin', 'split'):
        for standards in MODES:
            with page_mode(standards):
                p = rig.mount(rows, abc_objects(style), vp=(800, 500))
                healthy(p)
                where = f'{style} {mode_name(standards)}'
                texts, tips = readouts(rig, p['marks'])
                bad = [t for t in texts if '0.00×' in t]
                check(not bad, f'{where}: a zero multiple for a positive class: {bad[:2]}')
                # the item rows and every class holding a positive value: no zero share, no unqualified 100%
                for m, items in tips:
                    d = dict(items)
                    kind, name = m['data'].get('abcKind'), m['data'].get('abcName')
                    vals = ' | '.join(f'{k}: {v}' for k, v in items if k in (STR['Abc_Tip_Value'], STR['Abc_Tip_ShareOfValue'], STR['Abc_Tip_Multiple']))
                    if kind == 'item' or (kind == 'class' and d.get(STR['Abc_Tip_Items'], '').startswith('1 ')):
                        check(not ZERO_SHARE.search(vals), f'{where}: {kind} {name} reads a zero share: {vals}')
                        check('(100%)' not in vals and ': 100%' not in vals, f'{where}: {kind} {name} reads an unqualified 100%: {vals}')
                seen.append(f'{where} ok')
    got = at.pure([{'fn': 'classifyAbc', 'args': [[{'index': 0, 'value': 1e300, 'label': 'a'}, {'index': 1, 'value': 1e-100, 'label': 'b'}], 0,
                                                {'aCut': 80, 'bCut': 95, 'rule': 'before', 'rowLimit': 6}]}])[0]
    return f'{len(seen)} renders; classifyAbc tail share {got["rows"][1]["share"]}, class C concentration {got["classes"]["C"]["concentration"]}'


# ─── M05 F5: positive amounts that round to zero ─────────────────────

AMOUNT = re.compile(re.escape(STR['Abc_Tip_Value']) + r':? ([^,(|]+?)(?: \(([^)]*)\))?(?=,|$| \|)')


@case('M05', 'a positive amount the format rounds to zero shows its first significant digit or a truthful bound (tooltips, accessible names)')
def m05(rig):
    seen = []
    small = {'0.0004', '0.0002', '0.0001', '0.0006', '0.0007'}
    cases = [([0.0004, 0.0002, 0.0001], None, small), ([0.0004, 0.0002, 0.0001], '0.00', small),
             ([1e300, 1e-100], None, None)]
    for values, fmt, want in cases:
        rows = [{'category': f'Lot {i}', 'total': v} for i, v in enumerate(values)]
        extra = {'formats': {'total': fmt}} if fmt else {}
        for style in ('rows', 'twin'):
            for standards in MODES:
                with page_mode(standards):
                    p = rig.mount(rows, abc_objects(style), vp=(800, 500), **extra)
                    healthy(p)
                    texts, tips = readouts(rig, p['marks'])
                    where = f'{values} format {fmt} {style} {mode_name(standards)}'
                    amounts = set()
                    for t in texts:
                        for a, share in AMOUNT.findall(t):
                            if share != '0%':   # an empty class's amount is a true zero
                                amounts.add(a.strip())
                    zero = sorted(a for a in amounts if re.fullmatch(r'[0.,]+', a))
                    check(amounts, f'{where}: no amounts found')
                    check(not zero, f'{where}: a positive amount reads as zero: {zero} (all {sorted(amounts)})')
                    if want is not None:
                        check(amounts <= want, f'{where}: amounts {sorted(amounts)}, want within {sorted(want)}')
                    seen.append(f'{values[0]}/{fmt}/{style}/{mode_name(standards)[0]} {sorted(a[:12] for a in amounts)}')
    return '; '.join(seen[::4])


# ─── M06 F6: Twin at 90x60 ───────────────────────────────────────────

M06_JOBS = [(standards, style, pad, title, n, theme, font) for standards in MODES for style in ('twin', 'rows', 'split')
            for pad in (0, 16, 32) for title in (False, True) for n in (3, 19) for theme in ('light', 'dark', 'hc')
            for font in (9, 12, 24)]


def _scan_chunk(chunk):
    """[(idx, (standards, rows, objects, size, theme, js))] -> {idx: result} in one Chrome with real scrollbars."""
    out = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        rig = at.Rig(browser, render.OUT_ROOT / 'bundle' / 'visual.js')
        for idx, (standards, rows, objs, size, theme, js) in chunk:
            with page_mode(standards):
                try:
                    p = rig.mount(rows, objs, theme='hc' if theme == 'hc' else 'light', vp=size)
                    health = [] if (not p['pageErrors'] and not p['failed'] and p['finished'] == p['started'] > 0) else [f'health {p["pageErrors"][:1]} {p["failed"][:1]}']
                    out[idx] = {'scan': rig.page.evaluate(js), 'health': health}
                except Exception as e:
                    out[idx] = {'error': f'{type(e).__name__}: {e}'}
                finally:
                    rig.close()
        browser.close()
    return out


def scan_pool(jobs):
    from multiprocessing import get_context
    items = list(enumerate(jobs))
    workers = f4.worker_count()
    with get_context('spawn').Pool(workers) as pool:
        parts = pool.map(_scan_chunk, [c for c in (items[i::workers] for i in range(workers)) if c])
    by = {}
    for part in parts:
        by.update(part)
    return [by[i] for i in range(len(jobs))]


@case('M06', 'no figure cut sideways at 90x60 (review 7 matrix: Twin, Rows, Split; padding 0/16/32; title; 3/19 rows; light/dark/HC; font 9/12/24; both page modes)')
def m06(rig):
    jobs = [(st, bays(n), review7_objects(style, pad, title, theme, font), (90, 60), theme, f6.SCAN_XY)
            for st, style, pad, title, n, theme, font in M06_JOBS]
    res = scan_pool(jobs)
    bad, by = [], {}
    for job, r in zip(M06_JOBS, res):
        st, style, pad, title, n, theme, font = job
        tag = f'{style} {mode_name(st)} pad {pad} title {title} rows {n} {theme} font {font}'
        if 'error' in r:
            raise RuntimeError(f'{tag}: {r["error"]}')
        s = r['scan']
        probs = list(r['health'])
        if s.get('noLayer'):
            probs.append('no layer')
        else:
            if s['cutX']:
                probs.append(f'text cut sideways: {s["cutX"][0]}')
            if s['body'] and s['body']['overX'] > 0:
                probs.append(f'body overflows sideways by {s["body"]["overX"]}px')
        if probs:
            by[style] = by.get(style, 0) + 1
            bad.append(f'{tag}: {probs[0]}')
    check(not bad, f'{len(bad)}/{len(jobs)} renders cut a figure sideways (by style {by}); first {bad[:3]}')
    return f'{len(jobs)} renders at 90x60: no text cut sideways, no sideways overflow'


# ─── M07 F7: blank Totals on a 40..60 px card ────────────────────────

M07_ROWS = [{'category': 'Harbour', 'total': None}, {'category': 'Ridge', 'total': None}]
M07_JOBS = [(standards, h, title, pad) for standards in MODES for h in range(40, 61) for title in (True, False) for pad in (0, 16, 32)]
M07_JS = r'''() => {
  const host = document.getElementById('host');
  const sc = host.querySelector('.time-breakdown-scroll'), layer = host.querySelector('.tb-abc-layer');
  const st = layer && layer.querySelector('.tb-abc-state');
  // a scroller: a classic bar, or overflow on an axis the element can scroll (overflow hidden or clip cannot)
  const can = v => v !== 'hidden' && v !== 'clip' && v !== 'visible';
  const bars = e => { if (!e) return null; const cs = getComputedStyle(e);
    return {barV: e.offsetWidth - e.clientWidth, barH: e.offsetHeight - e.clientHeight,
            overY: can(cs.overflowY) ? e.scrollHeight - e.clientHeight : 0, overX: can(cs.overflowX) ? e.scrollWidth - e.clientWidth : 0}; };
  const shown = e => { for (let x = e; x && x !== host; x = x.parentElement) { const cs = getComputedStyle(x);
      if (cs.display === 'none' || cs.visibility === 'hidden' || x.classList.contains('tb-abc-sr')) return false; } return true; };
  const lr = layer.getBoundingClientRect(), hr = host.getBoundingClientRect();
  // the message's visible text lines: inside the layer's padding box and the host
  const lines = [];
  if (st) { const w = document.createTreeWalker(st, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) { if (!n.textContent.trim() || !shown(n.parentElement)) continue;
      const rg = document.createRange(); rg.selectNodeContents(n);
      const clamp = n.parentElement.closest('.tb-abc-state-clamp');
      const cr = clamp ? clamp.getBoundingClientRect() : null;
      for (const r of Array.from(rg.getClientRects())) { if (r.height < 1) continue;
        if (cr && (r.top >= cr.bottom - 0.5)) continue;   // clamped away by its own line clamp
        lines.push({text: n.textContent.trim().slice(0, 30), whole: r.top >= Math.max(lr.top, hr.top) - 0.5 && r.bottom <= Math.min(lr.bottom, hr.bottom) + 0.5}); } } }
  const title = document.querySelector('svg .title, svg text.title, svg text');
  const titleEl = Array.from(document.querySelectorAll('svg text')).find(t => t.textContent.includes('Workload by depot'));
  const titleShown = !!titleEl && getComputedStyle(titleEl).display !== 'none' && titleEl.getBBox().width > 0;
  const aria = Array.from(layer.querySelectorAll('.tb-abc-sr')).map(e => e.textContent).join(' | ');
  return {outer: bars(sc), layer: bars(layer), body: bars(layer.querySelector('.tb-abc')), lines, titleShown,
          hover: st ? st.title || '' : '', aria, mode: document.compatMode};
}'''


@case('M07', 'a blank-Totals card 40..60 px tall (title on/off, padding 0/16/32, both page modes): no outer or layer scrollbar; '
             'the message shows a whole line; the title yields to it (kept in the hover text and the accessible name)')
def m07(rig):
    bad, n, yielded = [], 0, 0
    for standards, h, title, pad in M07_JOBS:
        mine = []
        with page_mode(standards):
            p = rig.mount(M07_ROWS, f4.objects_for('rows', title, (pad, pad, pad, pad)), vp=(320, h))
            healthy(p)
            s = rig.page.evaluate(M07_JS)
        n += 1
        tag = f'{mode_name(standards)} 320x{h} title {title} pad {pad}'
        for k in ('outer', 'layer', 'body'):
            b = s[k]
            if b and (b['barV'] > 0 or b['barH'] > 0 or b['overY'] > 0 or b['overX'] > 0):
                mine.append(f'{tag}: {k} scrolls {b}')
                break
        whole = [l for l in s['lines'] if l['whole']]
        if not whole:
            mine.append(f'{tag}: no whole line of the message is visible (title shown {s["titleShown"]}; lines {s["lines"][:2]})')
        if any(not l['whole'] for l in s['lines']):
            mine.append(f'{tag}: a message line is cut: {[l for l in s["lines"] if not l["whole"]][:1]}')
        if title and not s['titleShown']:
            yielded += 1
            if 'Workload by depot' not in s['hover'] or 'Workload by depot' not in s['aria']:
                mine.append(f'{tag}: the title yielded but is not in the hover text ({s["hover"][:40]!r}) and the accessible text ({s["aria"][:60]!r})')
        if mine:
            bad.append(mine[0])
    kinds = sorted({b.split(': ', 1)[1].split(' {')[0].split(' (')[0] for b in bad})
    check(not bad, f'{len(bad)}/{n} renders bad; kinds {kinds[:6]}; first {bad[:4]}')
    return f'{n} renders: no outer or layer scrollbar, a whole message line each; the title yielded on {yielded}'


# ─── M08 F8: whole lines at the detail viewport's rest positions ─────

M08_JS = r'''() => {
  const host = document.getElementById('host');
  const layer = host.querySelector('.tb-abc-layer');
  if (!layer) return {noLayer: true};
  const body = layer.querySelector('.tb-abc');
  if (!body) return {noBody: true};
  const scrolls = body.scrollHeight - body.clientHeight > 1 || body.offsetWidth - body.clientWidth > 0;
  const hidden = el => { for (let e = el; e && e !== host; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || e.classList.contains('tb-abc-sr')) return true; } return false; };
  const cutAt = () => { const r = body.getBoundingClientRect(), top = r.top + body.clientTop, bottom = top + body.clientHeight;
    const cut = []; const w = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) { if (!n.textContent.trim() || hidden(n.parentElement)) continue;
      const rg = document.createRange(); rg.selectNodeContents(n);
      for (const t of Array.from(rg.getClientRects())) { if (t.height < 1 || t.width < 0.5) continue;
        if ((t.top < top - 0.5 && t.bottom > top + 0.5) || (t.top < bottom - 0.5 && t.bottom > bottom + 0.5))
          cut.push(`'${n.textContent.trim().slice(0, 16)}' [${t.top.toFixed(1)},${t.bottom.toFixed(1)}] viewport [${top.toFixed(1)},${bottom.toFixed(1)}]`); } }
    return cut; };
  if (!scrolls) return {scrolls: false};
  body.scrollTop = 0; const first = cutAt();
  body.scrollTop = body.scrollHeight; const last = cutAt();
  body.scrollTop = 0;
  return {scrolls: true, first, last};
}'''
M08_SIZES = [(90, 60), (110, 420), (120, 80), (160, 100), (200, 150), (300, 200)]
M08_JOBS = [(standards, style, size, pad, title, n) for standards in MODES for style in ('rows', 'twin', 'split')
            for size in M08_SIZES for pad in (0, 16, 32) for title in (False, True) for n in (3, 19)]


@case('M08', 'a scrolling detail viewport shows whole text lines at its first and last rest positions (review 7 sizes, every style, real scrollbars)')
def m08(rig):
    jobs = [(st, bays(n), review7_objects(style, pad, title), size, 'light', M08_JS) for st, style, size, pad, title, n in M08_JOBS]
    res = scan_pool(jobs)
    bad, scrolled = [], 0
    for job, r in zip(M08_JOBS, res):
        st, style, size, pad, title, n = job
        tag = f'{style} {mode_name(st)} {size[0]}x{size[1]} pad {pad} title {title} rows {n}'
        if 'error' in r:
            raise RuntimeError(f'{tag}: {r["error"]}')
        s = r['scan']
        if r['health']:
            bad.append(f'{tag}: {r["health"][0]}')
        if not s.get('scrolls'):
            continue
        scrolled += 1
        if s['first'] or s['last']:
            bad.append(f'{tag}: part of a line at rest ({"first" if s["first"] else "last"}): {(s["first"] or s["last"])[0]}')
    check(not bad, f'{len(bad)}/{len(jobs)} renders bad ({scrolled} scroll); first {bad[:3]}')
    return f'{len(jobs)} renders, {scrolled} with a scrolling detail viewport: whole lines at the first and last rest positions'


class LazyBrowser(f6.LazyBrowser):
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--json', default='')
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(',') if x.strip()}
    unknown = only - {cid for cid, _, _ in CASES}
    if unknown:
        print(f"HARNESS ERROR: unknown case(s) {sorted(unknown)}")
        sys.exit(2)
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    with sync_playwright() as runner:
        browser = LazyBrowser(runner)
        rig = at.Rig(browser, bundle)
        for cid, title, fn in CASES:
            if only and cid not in only:
                continue
            t0 = time.perf_counter()
            try:
                detail, ok = fn(rig), True
            except Fail as e:
                ok, detail = False, f'FAIL: {e}'
            except Exception as e:  # an exception is a failure, never a skip
                ok, detail = False, f'ERROR: {type(e).__name__}: {e}'
            finally:
                rig.close()
            ms = (time.perf_counter() - t0) * 1000
            results.append({'id': cid, 'title': title, 'passed': ok, 'detail': detail, 'ms': round(ms)})
            print(f"{'PASS' if ok else 'FAIL'} {cid} {title} :: {detail} ({ms:.0f} ms)", flush=True)
        browser.close()
    passed = sum(1 for r in results if r['passed'])
    print(f'FIX7 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
