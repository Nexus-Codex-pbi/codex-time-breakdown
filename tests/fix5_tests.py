#!/usr/bin/env python3
"""Fix round 5 named cases (ABC mode only): Codex review at 11bf1e3. Each case was run red against 11bf1e3 before
its fix (tests/README.md, fix round 5).

  K01 item 1  explanatory states fit the card: all-zero, blank and negative Totals (with a long display name), a
              negative segment, binding errors (no measure, two Totals) and bad cutoffs, every style, 200x150 ..
              720x400, title on/off, padding default/0/16/32 (dark and high contrast at the two smallest sizes; and
              three cards below every style's minimum, 160x100 / 150x80 / 140x60, where only whole lines show),
              STANDARDS mode (<!doctype html>) with real scrollbars: nothing half drawn or outside the card, no
              scroll; the full explanation stays in the DOM and on hover when the visible text is the short form
  K02 item 2  tiny shares are bounds, not false figures: Main=1000000 / Tail=1 (and two more extreme fixtures) show
              ">99.9%" and "<0.1%" in visible labels and class tooltips; every displayed share agrees with an exact
              Fraction oracle; ordinary shares keep their largest-remainder set (sum 100.0)
  K05 item 5  displayed totals keep small values beside large ones: overall, class and fold amounts equal the
              correctly rounded exact sum of the inputs ([1e16] + [1]*11 -> 10,000,000,000,000,012); an amount past
              the number range reads as too large, never Infinity

  python3 tests/fix5_tests.py [--only K01] [--json OUT]
K01 always renders in standards mode (it sets TB_DOCTYPE=1 for itself and its worker processes); K02 and K05 follow
TB_DOCTYPE like every other suite.
"""
import argparse
import json
import os
import re
import sys
import time
from fractions import Fraction
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
import fix4_tests as f4  # noqa: E402
from abc_fixtures import abc_objects  # noqa: E402

check, Fail, healthy = at.check, at.Fail, at.healthy
STR = render.strings()
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


LONG = 'Extremely long author-defined measure name with a unit [hours]'
DEPOT_NAMES = [r['category'] for r in f4.DEPOTS]

# state -> (rows, extra mount config, objects overlay). Codex's reproduction (extra.py): the long display name.
STATES = {
    'allzero': ([{'category': f'Depot {i}', 'total': 0} for i in range(10)], {}, {}),
    'blank': ([{'category': 'Harbour', 'total': None}], {'names': {'total': LONG}}, {}),
    'negative': ([{'category': 'Harbour', 'total': -1}], {'names': {'total': LONG}}, {}),
    'negsegment': ([{'category': 'Harbour', 's1': -2, 's2': 3}, {'category': 'Ridge', 's1': 4, 's2': 1}],
                   {'names': {'s1': LONG}}, {}),
    'nomeasure': ([{'category': 'Harbour', 'sortOrder': 5}], {}, {}),
    'multitotal': ([{'category': 'Harbour', 'total': 10, 'total2': 99}, {'category': 'Ridge', 'total': 20, 'total2': 88}], {}, {}),
    'cutoffs': ([{'category': n, 'total': v} for n, v in zip(DEPOT_NAMES, [420, 300, 180, 120])], {}, {'abcSettings': {'aCut': 0}}),
}

STATE_JS = r'''() => {
  const st = document.querySelector('.tb-abc-state');
  if (!st) return null;
  const full = st.querySelector('.tb-abc-state-text');
  const shortEl = st.querySelector('.tb-abc-state-short');
  const visible = e => { for (let x = e; x && x !== st.parentElement; x = x.parentElement) { const cs = getComputedStyle(x);
      if (cs.display === 'none' || cs.visibility === 'hidden' || x.classList.contains('tb-abc-sr')) return false; } return true; };
  const walker = document.createTreeWalker(st, NodeFilter.SHOW_TEXT), shown = [];
  for (let n; (n = walker.nextNode());) if (n.textContent.trim() && visible(n.parentElement)) shown.push(n.textContent.trim());
  const r = st.getBoundingClientRect(), layer = st.parentElement.getBoundingClientRect();
  return { full: full ? full.textContent : null, fullHidden: full ? !visible(full) : null,
           short: shortEl ? shortEl.textContent : null, shortAria: shortEl ? shortEl.getAttribute('aria-hidden') : null,
           shown, title: st.title || '', role: st.getAttribute('role'), mode: document.compatMode,
           top: r.top, layerTop: layer.top };
}'''


BELOW_MIN = [(160, 100), (150, 80), (140, 60)]


def state_jobs():
    sizes_all = f4.SIZES
    for state in STATES:
        for style in ('split', 'rows', 'twin'):
            for size in sizes_all:
                for title in (True, False):
                    for pad in f4.PADS:
                        yield state, style, size, 'light', title, pad
            for size in sizes_all[:2]:
                for theme in ('dark', 'hc'):
                    for pad in (None, (32, 32, 32, 32)):
                        yield state, style, size, theme, True, pad
            # below every style's minimum: the short form keeps only whole lines (fitAbcState's last level)
            for size in BELOW_MIN:
                for pad in (None, (32, 32, 32, 32)):
                    yield state, style, size, 'light', True, pad


def _state_chunk(arg):
    os.environ['TB_DOCTYPE'] = '1'
    chunk = arg
    out = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        rig = at.Rig(browser, render.OUT_ROOT / 'bundle' / 'visual.js')
        for idx, (state, style, size, theme, title, pad) in chunk:
            rows, extra, overlay = STATES[state]
            name = f"{state}_{style}_{size[0]}x{size[1]}_{theme}_{'T' if title else 'noT'}_{'def' if pad is None else pad[0]}"
            try:
                objs = render.deep_merge(f4.objects_for(style, title, pad), overlay)
                p = rig.mount(rows, objs, theme=theme, vp=size, **extra)
                res = {'scan': rig.page.evaluate(f4.SCAN), 'state': rig.page.evaluate(STATE_JS),
                       'health': [] if (not p['pageErrors'] and not p['failed'] and p['finished'] == p['started'] > 0) else
                       [f"errors {p['pageErrors'][:1]} failed {p['failed'][:1]} events {p['started']}/{p['finished']}"]}
            except Exception as e:  # reported as a render error by the case, never skipped
                res = {'error': f'{type(e).__name__}: {e}'}
            finally:
                rig.close()
            out[idx] = (name, state, res)
        browser.close()
    return out


def _short_strings():
    roles = [v for k, v in STR.items() if k.startswith('Abc_Role_')]
    out = set()
    for k, v in STR.items():
        if k.startswith('Abc_State_') and k.endswith('Short'):
            out.update({v.replace('{0}', r) for r in roles} if '{0}' in v else {v})
    return out


@case('K01', 'explanatory states (all-zero, blank, negative, negative segment, binding errors, cutoffs) fit the card in standards mode with real scrollbars')
def k01(rig):
    from multiprocessing import get_context
    jobs = list(enumerate(state_jobs()))
    workers = f4.worker_count()
    chunks = [jobs[i::workers] for i in range(workers)]
    with get_context('spawn').Pool(workers) as pool:
        parts = pool.map(_state_chunk, [c for c in chunks if c])
    by = {}
    for part in parts:
        by.update(part)
    results = [by[k] for k in sorted(by)]
    # the full explanation of each state, read where nothing constrains it (720x400, no title, padding 0)
    reference = {}
    for name, state, res in results:
        if name.endswith('_720x400_light_noT_0') and 'error' not in res and res['state']:
            reference.setdefault(state, res['state']['full'])
    shorts = _short_strings()
    # review F3 for states: padding yields before the content changes. Where the default padding shows the full
    # message, the same card at padding 16 / 32 must show it too (the padding yields, not the text).
    full_at_default = {}
    for name, state, res in results:
        if name.endswith('_def') and 'error' not in res and res['state']:
            full_at_default[name[:-len('_def')]] = res['state']['short'] is None
    bad, counts, short_used, hidden_below = [], {'scroll': 0, 'half': 0}, set(), []
    for name, state, res in results:
        if 'error' in res:
            raise RuntimeError(f'{name}: render error {res["error"]}')
        probs = list(res['health'])
        st, scan = res['state'], res['scan']
        if not st:
            probs.append('no state rendered')
        else:
            if st['mode'] != 'CSS1Compat':
                probs.append(f"document mode {st['mode']}, not standards")
            if st['role'] != 'status':
                probs.append(f"state role {st['role']}")
            if st['full'] != reference.get(state):
                probs.append(f"full text {st['full']!r} differs from the reference {reference.get(state)!r}")
            below = any(f'_{w}x{h}_' in name for w, h in BELOW_MIN)
            if not st['shown']:
                if below:
                    hidden_below.append(name)
                else:
                    probs.append('no visible state text')
            if st['short'] is not None:
                short_used.add(state)
                if not st['fullHidden']:
                    probs.append('short form shown but the full text is still visible')
                if st['full'] not in st['title']:
                    probs.append(f"short form without the full text on hover: {st['title']!r}")
                if st['short'] not in shorts:
                    probs.append(f"short text {st['short']!r} is not a short state string")
                if st['shortAria'] != 'true':
                    probs.append('short text is read twice (not aria-hidden)')
        stem, _, padv = name.rpartition('_')
        if st and padv in ('16', '32') and full_at_default.get(stem) and st['short'] is not None:
            probs.append(f'short form at padding {padv} where the default padding shows the full message (padding must yield first)')
        for k in ('halfText', 'offText', 'halfBox', 'offBox'):
            if scan.get(k):
                counts['half'] += 1
                probs.append(f"{k} {len(scan[k])}: {scan[k][0]}")
                break
        for k in ('body', 'layer'):
            if scan.get(k) and (scan[k]['bar'] > 0 or scan[k]['over'] > 1):
                counts['scroll'] += 1
                probs.append(f"{k} scrolls: bar {scan[k]['bar']}px, overflow {scan[k]['over']}px")
        if probs:
            bad.append(f'{name}: {probs[0]}')
    n = len(results)
    check(len(reference) == len(STATES), f'reference renders for {sorted(reference)} of {sorted(STATES)}')
    check(not bad, f"{len(bad)}/{n} renders bad (half drawn {counts['half']}, scrolls {counts['scroll']}); first: {bad[:4]}")
    return (f'{n} standards-mode renders clean; short form used by {sorted(short_used)}; below the minimum, '
            f'{len(hidden_below)} renders too short for one whole line show only the full text on hover and to screen readers')


# ─── K02 item 2: tiny shares ─────────────────────────────────────────

def exact_pct(num, den):
    return Fraction(num) * 100 / Fraction(den)


def truthful(label, exact):
    """Is `label` a true statement about the exact percentage `exact` (a Fraction)? An independent oracle:
    "0%" / "100%" only when exact; "<0.1%" / ">99.9%" are bounds; "x.y%" must lie within a tenth of the truth and
    may not stand for a share under 0.05% or over 99.95% (it would round to 0.0 / 100.0)."""
    if label == '0%':
        return exact == 0
    if label == '100%':
        return exact == 100
    if label == '<0.1%':
        return 0 < exact < Fraction(1, 10)
    if label == '>99.9%':
        return Fraction(999, 10) < exact < 100
    m = re.fullmatch(r'(\d+\.\d)%', label)
    if not m:
        return False
    shown = Fraction(m.group(1))
    return abs(shown - exact) < Fraction(1, 10) and Fraction(1, 20) <= exact <= Fraction(1999, 20)


def oracle_classes(values, a_cut=80, b_cut=95):
    """Classes by the 'before' rule in exact arithmetic (Fraction), ranked by value desc then input order."""
    order = sorted(range(len(values)), key=lambda i: (-values[i], i))
    total = sum(Fraction(v) for v in values)
    run, cls = Fraction(0), {}
    for i in order:
        before = run * 100 / total
        cls[i] = 'C' if values[i] == 0 else 'A' if before < a_cut else 'B' if before < b_cut else 'C'
        run += Fraction(values[i])
    out = {}
    for c in 'ABC':
        mem = [i for i in order if cls[i] == c]
        out[c] = {'items': exact_pct(len(mem), len(values)), 'value': sum((Fraction(values[i]) for i in mem), Fraction(0)) * 100 / total}
    return out


PCT_TOKEN = re.compile(r'[<>]?\d+(?:\.\d)?%')
EXTREME = {
    'main-tail': [1000000, 1],
    'main-two-tails': [1000000, 400, 1],
    'main-many-tails': [1000000] + [1] * 20,
}


def tooltips(rig, marks):
    out = []
    for i, m in enumerate(marks):
        if m['tab'] == 0 and m['role'] == 'button':
            tip = rig.act(i, 'focus')['tip']
            if tip:
                out.append((m, tip[0]['items']))
    return out


@case('K02', 'tiny shares read as bounds (">99.9%", "<0.1%") in labels and tooltips, against an exact oracle; ordinary shares keep a set summing to 100.0')
def k02(rig):
    tip_items, tip_value = STR['Abc_Tip_Items'], STR['Abc_Tip_Value']
    seen, n = [], 0
    for fx, values in EXTREME.items():
        rows = [{'category': f'Site {i}', 'total': v} for i, v in enumerate(values)]
        want = oracle_classes(values)
        for style in ('twin', 'split', 'rows'):
            p = rig.mount(rows, abc_objects(style), vp=(800, 500), formats={'total': '0'})
            healthy(p)
            n += 1
            where = f'{fx} {style}'
            text = rig.page.locator('.tb-abc').inner_text()
            tokens = PCT_TOKEN.findall(text)
            check('>99.9%' in tokens, f'{where}: no ">99.9%" in the visible labels {tokens}')
            if style != 'split' or fx != 'main-many-tails':
                check('<0.1%' in tokens, f'{where}: no "<0.1%" in the visible labels {tokens}')
            # the materially false figures Codex saw, as whole tokens (not inside a bound)
            check('99.9%' not in tokens and '0.1%' not in tokens, f'{where}: a tiny share reads as a figure: {tokens}')
            for m, items in tooltips(rig, p['marks']):
                d = dict(items)
                if m['data'].get('abcKind') == 'class':
                    c = m['data'].get('abcClass')
                    for key, measure in ((tip_items, 'items'), (tip_value, 'value')):
                        lab = re.search(r'\(([^)]*)\)\s*$', d.get(key, ''))
                        check(lab, f'{where}: class {c} tooltip {key} {d.get(key)!r} has no share')
                        check(truthful(lab.group(1), want[c][measure]),
                              f'{where}: class {c} {measure} share {lab.group(1)!r} is false for exact {float(want[c][measure]):.10f}%')
                for k, v in items:
                    for tok in PCT_TOKEN.findall(str(v)):
                        check(tok not in ('99.9%', '0.1%'), f'{where}: tooltip {k} {v!r} shows a tiny share as a figure')
            seen.append(f'{fx}/{style} {sorted(set(tokens))}')
    # the wider bound labels fit small cards too (nothing half drawn, nothing scrolls, real scrollbars)
    small = 0
    rows = [{'category': f'Site {i}', 'total': v} for i, v in enumerate(EXTREME['main-tail'])]
    for style in ('twin', 'split', 'rows'):
        for size in ((200, 150), (300, 200), (440, 300)):
            for title in (True, False):
                healthy(rig.mount(rows, f4.objects_for(style, title, None), vp=size, formats={'total': '0'}))
                probs = f4.problems_of(rig.page.evaluate(f4.SCAN))
                check(not probs, f'main-tail {style} {size[0]}x{size[1]} title {title}: {probs[:2]}')
                small += 1
    # ordinary shares: one largest-remainder set per measure that sums to exactly 100.0, each share truthful
    values = [600, 250, 100, 50, 7, 3]
    rows = [{'category': f'Site {i}', 'total': v} for i, v in enumerate(values)]
    want = oracle_classes(values)
    p = rig.mount(rows, abc_objects('twin'), vp=(800, 500))
    healthy(p)
    shares = {}
    for m, items in tooltips(rig, p['marks']):
        if m['data'].get('abcKind') == 'class':
            d = dict(items)
            c = m['data'].get('abcClass')
            shares[c] = re.search(r'\(([^)]*)\)\s*$', d[tip_value]).group(1)
            check(truthful(shares[c], want[c]['value']), f'ordinary: class {c} value share {shares[c]} vs exact {float(want[c]["value"])}')
    total = sum(Fraction(s.rstrip('%')) for s in shares.values() if re.fullmatch(r'\d+(\.\d)?%', s))
    check(len(shares) == 3 and total == 100, f'ordinary class value shares {shares} sum to {float(total)}, not 100.0')
    # the pure formatters, beside (never as) the oracle
    got = at.pure([{'fn': 'pct', 'args': [v]} for v in (0.999999, 0.0000004, 0.5)])
    check(got == ['>99.9%', '<0.1%', '50.0%'], f'pct {got}')
    review6 = review6_band(rig)
    prop = pctset_property()
    return (f'{n} extreme renders truthful, {small} small main-tail cards fit ({"; ".join(seen[:3])} ...); ordinary class shares '
            f'{shares} sum 100.0; {review6}; {prop}')


# Fix round 6 (review 6 F1): a share of half to one tenth that loses the largest-remainder hand-out printed "0.0%".
REVIEW6_ROWS = [{'category': 'Alpha', 'total': 7639}, {'category': 'Beta', 'total': 5.65}, {'category': 'Gamma', 'total': 1824}]
REVIEW6_CLASSES = [{'category': 'A1', 'total': 7997}, {'category': 'B1', 'total': 1997}, {'category': 'C1', 'total': 6}]
ZERO_TOKENS = ('0.0%', '0%')
ACCESSIBLE_JS = r'''() => Array.from(document.querySelectorAll('.tb-abc-layer [aria-label], .tb-abc-layer .tb-abc-sr'))
  .map(e => e.getAttribute('aria-label') || e.textContent)'''


def review6_band(rig):
    """Review 6 F1 data (Rows/Split/Twin 800x500, format 0.00): no "0.0%" for a non-zero share in the visible labels,
    the accessible names or the tooltips; Beta (0.0597%) reads "<0.1%" and the set's figures still sum to 100.0."""
    tip_value = STR['Abc_Tip_Value']
    checked = 0
    for fx, rows, overlay in (('alpha-beta-gamma', REVIEW6_ROWS, {}),
                              ('classes-79.9-99.9', REVIEW6_CLASSES, {'abcSettings': {'aCut': 79.9, 'bCut': 99.9}})):
        values = [r['total'] for r in rows]
        exact = {r['category']: exact_pct(Fraction(r['total']), sum(Fraction(v) for v in values)) for r in rows}
        want = oracle_classes(values, *((79.9, 99.9) if overlay else (80, 95)))
        for style in ('rows', 'split', 'twin'):
            p = rig.mount(rows, render.deep_merge(abc_objects(style), overlay), vp=(800, 500), formats={'total': '0.00'})
            healthy(p)
            where = f'review6 {fx} {style}'
            texts = [('visible', rig.page.locator('.tb-abc').inner_text())]
            texts += [('accessible', t) for t in rig.page.evaluate(ACCESSIBLE_JS)]
            for m, items in tooltips(rig, p['marks']):
                texts += [('tooltip', f'{k}: {v}') for k, v in items]
                if m['data'].get('abcKind') == 'class':
                    c = m['data'].get('abcClass')
                    lab = re.search(r'\(([^)]*)\)\s*$', dict(items).get(tip_value, ''))
                    check(lab and truthful(lab.group(1), want[c]['value']),
                          f'{where}: class {c} value share {lab and lab.group(1)!r} false for exact {float(want[c]["value"]):.6f}%')
            for kind, t in texts:
                bad = [tok for tok in PCT_TOKEN.findall(t) if tok in ZERO_TOKENS]
                check(not bad, f'{where}: a non-zero share prints as zero in the {kind} text {t[:160]!r}')
            if style == 'rows' and fx == 'alpha-beta-gamma':
                rows_text = texts[0][1]
                share = {}
                for name in exact:
                    mm = re.search(rf'{name}\s+([<>]?\d+(?:\.\d)?%)', rows_text)
                    check(mm, f'{where}: no share beside {name} in {rows_text[:200]!r}')
                    share[name] = mm.group(1)
                    check(truthful(share[name], exact[name]), f'{where}: {name} share {share[name]} false for exact {float(exact[name]):.6f}%')
                check(share['Beta'] == '<0.1%', f'{where}: Beta (exact {float(exact["Beta"]):.4f}%) reads {share["Beta"]}')
                figures = sum(Fraction(s.rstrip('%')) for s in share.values() if re.fullmatch(r'\d+(\.\d)?%', s))
                check(figures <= 100, f'{where}: the set {share} reads more than 100%: {float(figures)}')
                checked_rows = share
            checked += 1
    # direct: the reviewer's sets, and a share under half a tenth with the largest remainder (it must not win a tenth)
    got = at.pure([{'fn': 'pctSet', 'args': [s]} for s in ([7639, 5.65, 1824], [7997, 1997, 6], [3332, 3332, 3332, 4])])
    # fix round 7 (review 7 F3): beside a bound "<0.1%" the figures sum to at most 99.9 (was 80.7/19.3, 80.0/20.0, 33.4/...)
    check(got[0] == ['80.7%', '<0.1%', '19.2%'], f'pctSet [7639, 5.65, 1824] {got[0]}')
    check(got[1] == ['80.0%', '19.9%', '<0.1%'], f'pctSet [7997, 1997, 6] {got[1]}')
    check(got[2] == ['33.3%', '33.3%', '33.3%', '<0.1%'], f'pctSet [3332 x3, 4] {got[2]}')
    return f'review-6 band: {checked} renders, Rows {checked_rows}, pctSet {got}'


def pctset_property(n_sets=200000, seed=6):
    """Random sets over six decades (2..6 shares, some zeros): every label truthful against the exact Fraction share,
    no non-zero share labelled as zero, and the set's figures never sum past 100.0 (exactly 100.0 without a bound)."""
    import random
    rnd = random.Random(seed)
    sets = []
    for _ in range(n_sets):
        k = rnd.randint(2, 6)
        s = [0 if rnd.random() < 0.05 else round(10 ** rnd.uniform(-2, 4), rnd.choice((0, 2, 4))) for _ in range(k)]
        if not any(v > 0 for v in s):
            s[0] = 1
        sets.append(s)
    got = at.pure([{'fn': 'pctSet', 'args': [s]} for s in sets])
    zero_labelled, false_labels, over, bounded_sets, band = 0, [], [], 0, 0
    for s, labels in zip(sets, got):
        total = sum(Fraction(v) for v in s)
        band += sum(1 for v in s if Fraction(1, 20) <= Fraction(v) * 100 / total < Fraction(1, 10))
        has_bound = any(lab in ('<0.1%', '>99.9%') for lab in labels)
        bounded_sets += has_bound
        for v, lab in zip(s, labels):
            if v > 0 and lab in ZERO_TOKENS:
                zero_labelled += 1
            if not truthful(lab, Fraction(v) * 100 / total) and len(false_labels) < 3:
                false_labels.append((s, labels))
        figures = sum(Fraction(lab.rstrip('%')) for lab in labels if re.fullmatch(r'\d+(\.\d)?%', lab))
        # fix round 7 (review 7 F3): beside a bound "<0.1%" the figures sum to at most 99.9
        if figures > 100 or (not has_bound and labels.count('100%') == 0 and figures != 100) \
                or ('<0.1%' in labels and figures > Fraction(999, 10)):
            over.append((s, labels))
    check(zero_labelled == 0, f'property: {zero_labelled} non-zero shares labelled as zero in {n_sets} sets')
    check(not false_labels, f'property: false labels {false_labels}')
    check(not over, f'property: {len(over)} sets whose figures do not sum to 100.0 (or exceed it), first {over[:2]}')
    return f'property: {n_sets} random sets, 0 non-zero shares labelled as zero, every label truthful, {bounded_sets} sets carry a bound, {band} shares in the 0.05-0.1% band'


# ─── K05 item 5: displayed totals ────────────────────────────────────

def num(x):
    """A number read back from abc_pure.cjs JSON as a float: JavaScript writes the shortest round-trip digits
    (5e16 + 8 as 50000000000000010), which json.loads reads as an int that differs from the double it names."""
    return None if x is None else float(x)


def exact_sum(values):
    """The correctly rounded binary64 value of the exact sum (Fraction): the independent oracle."""
    s = sum(Fraction(v) for v in values)
    try:
        return float(s)
    except OverflowError:
        return None


TOTAL_FIXTURES = {
    'big-plus-ones': [1e16] + [1] * 11,
    'class-c-mixed': [8e17, 1.5e17, 4e16, 1e16] + [1] * 11,
    'many-ones': [1e16] + [1] * 2999,
}


@case('K05', 'overall, class and fold amounts equal the correctly rounded exact sum; past the number range reads as too large')
def k05(rig):
    out = []
    for fx, values in TOTAL_FIXTURES.items():
        rows = [{'index': i, 'label': f'C{i}', 'value': v} for i, v in enumerate(values)]
        model, = at.pure([{'fn': 'classifyAbc', 'args': [rows, 0, dict(at.DEFAULTS)]}])
        want_total = exact_sum(values)
        check(num(model['valueTotal']) == want_total, f'{fx}: overall total {model["valueTotal"]!r}, exact {want_total!r}')
        for c in 'ABC':
            mem = model['classes'][c]['members']
            want = exact_sum([values[i] for i in mem]) if mem else 0
            check(num(model['classes'][c]['valueSum']) == want, f'{fx}: class {c} amount {model["classes"][c]["valueSum"]!r}, exact {want!r}')
        view, = at.pure([{'fn': 'foldRows', 'args': [model['rows'], 1]}])
        for e in view:
            if e['kind'] == 'fold':
                f = e['fold']
                want = exact_sum([values[i] for i in f['members']])
                check(num(f['valueSum']) == want, f'{fx}: fold {f["cls"]} amount {f["valueSum"]!r}, exact {want!r}')
        out.append(f'{fx} total {int(want_total)}')
    # overflow: finite inputs whose exact sum lies past the number range
    big = [1.7e308, 1.7e308]
    model, = at.pure([{'fn': 'classifyAbc', 'args': [[{'index': i, 'label': 'x', 'value': v} for i, v in enumerate(big)], 0, dict(at.DEFAULTS)]}])
    check(exact_sum(big) is None and model['valueTotal'] is None, f'overflow total {model["valueTotal"]!r} (exact sum overflows)')
    near = [1.7e308, 1e292, 1]
    model, = at.pure([{'fn': 'classifyAbc', 'args': [[{'index': i, 'label': 'x', 'value': v} for i, v in enumerate(near)], 0, dict(at.DEFAULTS)]}])
    check(num(model['valueTotal']) == exact_sum(near), f'near-max total {model["valueTotal"]!r}, exact {exact_sum(near)!r}')
    # what the reader sees: the Twin footer and the class tooltips, plain number format
    values = TOTAL_FIXTURES['big-plus-ones']
    p = rig.mount([{'category': f'C{i}', 'total': v} for i, v in enumerate(values)], abc_objects('twin'), vp=(800, 500), formats={'total': '0'})
    healthy(p)
    text = rig.page.locator('.tb-abc').inner_text()
    # fix round 8: format '0' has no grouping comma, so the footer prints no thousands separator (owner ruling)
    want_text = f'{int(exact_sum(values))}'
    check(want_text in text, f'visible total: {want_text} not in {text[-160:]!r}')
    values = TOTAL_FIXTURES['class-c-mixed']
    p = rig.mount([{'category': f'C{i}', 'total': v} for i, v in enumerate(values)], abc_objects('twin'), vp=(800, 500), formats={'total': '0'})
    healthy(p)
    c_tip = [dict(items) for m, items in tooltips(rig, p['marks']) if m['data'].get('abcKind') == 'class' and m['data'].get('abcClass') == 'C']
    want_c = exact_sum([4e16, 1e16] + [1] * 11)
    shown = re.match(r'([\d,]+)', c_tip[0][STR['Abc_Tip_Value']]) if c_tip else None
    # past 2^53 the formatter writes the double's shortest digits (5e16 + 8 reads 50,000,000,000,000,010): the shown
    # figure must name the correctly rounded exact sum's double (the naive sum, 5e16, names another)
    check(shown and float(shown.group(1).replace(',', '')) == want_c, f'class C tooltip value {c_tip[:1]}, exact sum rounds to {int(want_c):,}')
    want_c = shown.group(1)
    return '; '.join(out) + f'; visible footer {want_text}; class C tooltip {want_c}; overflow -> too large'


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
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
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
    print(f'FIX5 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
