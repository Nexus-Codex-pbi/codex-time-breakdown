#!/usr/bin/env python3
"""Fix round 2 named cases (#1140, Codex ruling docs/research/2026-11-17-codex-ruling-time-breakdown-abc.md).
Each case was written red against d85f6e1 before its fix. Expected texts are the ruling's copy written out
here, and expected values come from exact (integer / Fraction) arithmetic, never from production helpers.

  G01 ruling s2  a finite negative bound segment rejects the whole calculation even when another bound
                 segment of that category is blank; the state counts affected categories and names the
                 segment input (never a "negative Segment 1 + Segment 2 reading")
  G02 ruling s2  the at most three non-negative segments are summed with compensation; overflow stays its
                 own exclusion; tied exact sums reach the identity tie-break
  G03 ruling s2  exclusion wording: "Total is blank, nonnumeric or nonfinite" / "at least one bound segment
                 is blank, nonnumeric or nonfinite"; "Eligible received categories"; exclusions in the
                 tooltip and accessible context
  G04 ruling s3  ranking-source disclosure in every style (light/dark/hc x narrow/wide), tooltip and
                 accessible description; an explicit unit never hides the ranked measure; role fallbacks,
                 duplicate names, mismatched segment formats
  G05 brief 5    non-timing cost guard at 30,000 rows: identity keys O(n), body draws per update bounded,
                 DOM nodes bounded by the row limit

  python3 tests/fix2_tests.py [--only G01,G04] [--json OUT]
"""
import argparse
import json
import sys
import time
from fractions import Fraction
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows, segment_rows  # noqa: E402

check, Fail, pure, healthy = at.check, at.Fail, at.pure, at.healthy
CASES = []
SHARE_RULE = 'ABC shares need values of zero or more, so no classes are shown: filter out or correct the negative'


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


def cat(columns, labels=None):
    """A categorical DataView for bindAbc: columns = [(role, values, displayName, format)]."""
    n = len(columns[0][1])
    return {'categories': [{'source': {'roles': {'category': True}}, 'values': labels or [f'r{i}' for i in range(n)]}],
            'values': [{'source': {'roles': {c[0]: True}, 'format': (c[3] if len(c) > 3 else '#,0'), 'displayName': c[2]}, 'values': c[1]}
                       for c in columns]}


def bind(columns, labels=None):
    return pure([{'fn': 'bindAbc', 'args': [cat(columns, labels)]}])[0]


def tip_items(rig, i=0):
    return dict(rig.act(i, 'mousemove')['tip'][0]['items'])


def description(rig):
    return rig.page.evaluate("() => { const m = document.querySelector('.tb-abc-mark[aria-describedby]'); const id = m && m.getAttribute('aria-describedby');"
                             " const d = id && document.getElementById(id); return d ? d.textContent : null; }")


# ─── G01 ────────────────────────────────────────────────────────────

@case('G01', 'negative segment detection precedes blank exclusion; whole-calculation refusal names the segment input')
def g01(rig):
    # ruling fixture: Bad [-5, null], Good [10, 10]
    b = bind([('segment1', [-5, 10], 'Dispatch Time'), ('segment2', [None, 10], 'Travel Time')], ['Bad', 'Good'])
    check(b.get('status') == 'ok' and b.get('negative') == 1 and b.get('excluded') == 0,
          f"bindAbc Bad[-5,null] Good[10,10]: negative {b.get('negative')} excluded {b.get('excluded')} rows {[r['label'] for r in b.get('rows', [])]}")
    check(b.get('negativeRoles') == ['segment1'], f"negative roles {b.get('negativeRoles')}")
    # offset by a positive segment: the sum is +5, still a negative SEGMENT reading
    b2 = bind([('segment1', [-5], 'Dispatch Time'), ('segment2', [10], 'Travel Time')], ['Bad'])
    check(b2.get('negative') == 1 and b2.get('negativeRoles') == ['segment1'], f'[-5, 10]: {b2}')
    # rendered: one affected category, named input, no classes, Bad not reported as excluded
    names = {'s1': 'Dispatch Time', 's2': 'Travel Time'}
    rows = [{'category': 'Bad', 's1': -5, 's2': None}, {'category': 'Good', 's1': 10, 's2': 10}]
    p = rig.mount(rows, abc_objects('split'), names=names)
    healthy(p)
    want1 = f'1 category has a negative segment reading (Dispatch Time). {SHARE_RULE} value.'
    check(p['state'] == want1, f'state {p["state"]!r}, expected {want1!r}')
    check(not p['marks'] and not p['notices'], f'marks {len(p["marks"])} notices {p["notices"]}')
    # two categories, two inputs
    rows = [{'category': 'Bad', 's1': -5, 's2': 3}, {'category': 'Bad2', 's1': 4, 's2': -1}, {'category': 'Good', 's1': 10, 's2': 10}]
    p = rig.mount(rows, abc_objects('rows'), names=names)
    healthy(p)
    want2 = f'2 categories have a negative segment reading (Dispatch Time, Travel Time). {SHARE_RULE} values.'
    check(p['state'] == want2, f'state {p["state"]!r}, expected {want2!r}')
    # an unnamed Segment 2 falls back to its own role, never "Segment 1"
    p = rig.mount([{'category': 'Bad', 's2': -1}, {'category': 'Good', 's2': 2}], abc_objects('twin'), names={'s2': ''})
    want3 = f'1 category has a negative segment reading (Segment 2). {SHARE_RULE} value.'
    check(p['state'] == want3, f'unnamed Segment 2 state {p["state"]!r}')
    # Total bound: the Total's own negative state is unchanged (segments are not ranking inputs)
    p = rig.mount([{'category': 'A', 'total': -2, 's1': -9}, {'category': 'B', 'total': 5, 's1': 1}], abc_objects('split'))
    check(p['state'] == f'1 negative Avg Total Time reading. {SHARE_RULE} value.', f'Total negative state {p["state"]!r}')
    return f'Bad[-5,null]/Good: negative 1 (segment1), excluded 0, state {want1!r}; two categories name both inputs; unnamed Segment 2 named by role; Total mode unchanged'


# ─── G02 ────────────────────────────────────────────────────────────

def exact(values):
    """Correctly rounded double of the exact sum."""
    return float(sum((Fraction(v) for v in values), Fraction(0)))


@case('G02', 'segment sums are compensated (ruling fixture [1e16,1,1] vs [1e16,2,0]); overflow stays its own exclusion')
def g02(rig):
    sets = {'A': [1e16, 1, 1], 'B': [1e16, 2, 0], 'C': [2.0 ** 53, 1, 1], 'D': [1, 2.0 ** 53, 1], 'E': [0.1, 0.2, 0.3]}
    labels = list(sets)
    cols = [(f'segment{k + 1}', [sets[l][k] for l in labels], f'S{k + 1}') for k in range(3)]
    b = bind(cols, labels)
    got = {r['label']: r['value'] for r in b['rows']}
    want = {l: exact(v) for l, v in sets.items()}
    bad = {l: (got.get(l), want[l]) for l in labels if got.get(l) != want[l]}
    check(not bad, f'row values differ from the exact reference: {bad}')
    check(want['A'] == want['B'] == 10000000000000002.0, 'precondition: A and B exact sums are both 10000000000000002')
    # tied exact sums: the identity key decides, both ways round
    ab = [r for r in b['rows'] if r['label'] in ('A', 'B')]
    for keys, first in ((['k1', 'k0'], 'B'), (['k0', 'k1'], 'A')):
        key_of = {r['index']: keys[i] for i, r in enumerate(ab)}
        m = pure([{'fn': 'rankRows', 'args': [ab], 'keyOf': key_of}])[0]
        check(m[0]['label'] == first, f'keys {keys}: ranked {[r["label"] for r in m]}, expected {first} first (tie broken by identity)')
    # overflow kept: finite operands whose sum overflows are excluded and counted separately
    o = bind([('segment1', ['@@MAX', 1], 'S1'), ('segment2', ['@@MAX', 1], 'S2')], ['Big', 'Small'])
    check(o['excluded'] == 1 and o['overflow'] == 1 and [r['label'] for r in o['rows']] == ['Small'], f'overflow binding {o}')
    # rendered: A and B tie, so A (lower category index, identity cat:0) ranks first in Rows
    rows = [{'category': 'A', 's1': 1e16, 's2': 1, 's3': 1}, {'category': 'B', 's1': 1e16, 's2': 2, 's3': 0}]
    p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': 10}))
    healthy(p)
    order = [at.mark_name(m) for m in p['marks']]
    check(order == ['A', 'B'], f'Rows order {order} (tie: identity cat:0 first)')
    return f'A..E equal the exact reference {got}; A/B tie broken by identity both ways; MAX+MAX excluded as overflow; Rows order {order}'


# ─── G03 ────────────────────────────────────────────────────────────

@case('G03', 'exclusion wording "blank, nonnumeric or nonfinite"; "Eligible received categories"; exclusions in tooltip and description')
def g03(rig):
    rows = pareto_rows(12) + [{'category': 'x1', 'total': None}, {'category': 'x2', 'total': 'abc'}, {'category': 'x3', 'total': '@@Inf'}]
    p = rig.mount(rows, abc_objects('split'))
    healthy(p)
    want = '3 categories excluded: Avg Total Time is blank, nonnumeric or nonfinite.'
    check(p['notices'] == [want], f'Total notices {p["notices"]}, expected [{want!r}]')
    items = tip_items(rig)
    check(items.get('Data') == 'Eligible received categories', f"Data line {items.get('Data')!r}")
    check(items.get('Excluded') == want, f"tooltip Excluded {items.get('Excluded')!r}")
    d = description(rig) or ''
    check(want in d, f'description {d!r} lacks the exclusion')
    p = rig.mount(pareto_rows(12) + [{'category': 'x1', 'total': ' '}], abc_objects('rows'))
    one = '1 category excluded: Avg Total Time is blank, nonnumeric or nonfinite.'
    check(p['notices'] == [one], f'one-category notice {p["notices"]}')
    seg = segment_rows(pareto_rows(12)) + [{'category': 'y1', 's1': 1, 's2': None, 's3': 1}, {'category': 'y2', 's1': 'n/a', 's2': 1, 's3': 1}]
    p = rig.mount(seg, abc_objects('twin'))
    healthy(p)
    want_seg = '2 categories excluded: at least one bound segment (Avg Dispatch, Avg Travel, Avg At Scene) is blank, nonnumeric or nonfinite.'
    check(p['notices'] == [want_seg], f'segment notices {p["notices"]}, expected [{want_seg!r}]')
    check(all('text' not in n for n in p['notices']), 'notice still says "text"')
    # no exclusions: Data still the eligible denominator, no Excluded line
    p = rig.mount(pareto_rows(12), abc_objects('rows'))
    items = tip_items(rig)
    check(items.get('Data') == 'Eligible received categories' and 'Excluded' not in items, f'clean tooltip {items}')
    return f'{want!r}; {one!r}; {want_seg!r}; tooltip Data "Eligible received categories" + Excluded line; description carries the exclusion'


# ─── G04 ────────────────────────────────────────────────────────────

SOURCE_JS = """() => {
  const layer = document.querySelector('.tb-abc-layer');
  if (!layer) return null;
  const hit = Array.from(layer.querySelectorAll('*')).find(e => e.children.length === 0 && /^Ranked by: /.test(e.textContent));
  if (!hit) return null;
  const r = hit.getBoundingClientRect(), l = layer.getBoundingClientRect(), cs = getComputedStyle(hit);
  return { text: hit.textContent, inside: r.left >= l.left - 0.5 && r.right <= l.right + 0.5 && r.top >= l.top - 0.5 && r.bottom <= l.bottom + 0.5,
           size: r.width > 0 && r.height > 0, shown: cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0.5,
           clipped: hit.scrollWidth > hit.clientWidth + 1 };
}"""


def source_caption(rig):
    s = rig.page.evaluate(SOURCE_JS)
    check(s is not None, 'no visible "Ranked by:" caption in the ABC layer')
    check(s['inside'] and s['size'] and s['shown'] and not s['clipped'], f'caption not fully visible: {s}')
    return s['text']


@case('G04', 'ranking source shown in every style (light/dark/hc x narrow/wide), tooltip and description; unit never hides it')
def g04(rig):
    rows = pareto_rows(20)
    n = 0
    for style in ('split', 'rows', 'twin'):
        for theme in ('light', 'dark', 'hc'):
            for vp in ('narrow', 'wide'):
                p = rig.mount(rows, abc_objects(style, timeBreakdownStyle={'valueUnit': 't'}), theme=theme, vp=vp)
                healthy(p)
                text = source_caption(rig)
                check(text == 'Ranked by: Avg Total Time', f'{style}/{theme}/{vp}: caption {text!r}')
                items = tip_items(rig)
                check(items.get('Ranked by') == 'Avg Total Time', f'{style}/{theme}/{vp}: tooltip Ranked by {items.get("Ranked by")!r}')
                check('Ranked by: Avg Total Time' in (description(rig) or ''), f'{style}/{theme}/{vp}: description {description(rig)!r}')
                n += 1
    # Split legend amounts: the explicit unit, never the measure name standing in for a unit
    p = rig.mount(rows, abc_objects('split'))
    amounts = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-legend-line')).map(e => e.textContent)")[1::2]
    check(amounts and all('Avg Total Time' not in a for a in amounts), f'no-unit legend amounts {amounts}')
    # fallbacks and composites
    p = rig.mount([{'category': f'c{i}', 's2': v} for i, v in enumerate([9, 5, 2, 1])], abc_objects('rows'), names={'s2': ''})
    check(source_caption(rig) == 'Ranked by: Segment 2', f'unnamed single Segment 2: {source_caption(rig)!r}')
    p = rig.mount([{'category': f'c{i}', 'total': v} for i, v in enumerate([9, 5, 2, 1])], abc_objects('twin'), names={'total': ''})
    check(source_caption(rig) == 'Ranked by: Total', f'unnamed Total: {source_caption(rig)!r}')
    p = rig.mount(segment_rows(rows), abc_objects('split'))
    three = 'Sum of bound segments (Avg Dispatch + Avg Travel + Avg At Scene)'
    check(source_caption(rig) == f'Ranked by: {three}', f'three segments: {source_caption(rig)!r}')
    check(tip_items(rig).get('Ranked by') == three, f'three segments tooltip {tip_items(rig).get("Ranked by")!r}')
    dup = [{'category': f'c{i}', 's1': v, 's2': 1} for i, v in enumerate([9, 5, 2, 1])]
    p = rig.mount(dup, abc_objects('rows'), names={'s1': 'Time', 's2': 'Time'})
    check(source_caption(rig) == 'Ranked by: Sum of bound segments (Time (Segment 1) + Time (Segment 2))', f'duplicate names: {source_caption(rig)!r}')
    # the caption yields last, only where hiding it lets the body fit (F2: never scroll where it fits); the
    # tooltip still names the source. 300x200 with a title: Twin fits only without it; 440x300 keeps it.
    title = {'titleSettings': {'showTitle': True, 'titleText': 'Response time ABC'}}
    short = [{'category': f'S{i + 1}', 'total': v} for i, v in enumerate([50, 20, 10, 8, 5, 4, 2, 1])]
    fit_js = "() => { const b = document.querySelector('.tb-abc'), c = document.querySelector('.tb-abc-source');" \
             " return { over: b.scrollHeight - b.clientHeight, shown: !!c && getComputedStyle(c).display !== 'none' }; }"
    yielded = []
    for style in ('split', 'twin'):
        for vp in ((300, 200), (440, 300)):
            p = rig.mount(short, abc_objects(style, **title), vp=vp)
            healthy(p)
            f = rig.page.evaluate(fit_js)
            check(f['over'] <= 1, f'{style} {vp}: body scrolls {f["over"]}px with the caption {"shown" if f["shown"] else "hidden"}')
            check(tip_items(rig).get('Ranked by') == 'Avg Total Time', f'{style} {vp}: tooltip lost the source')
            if vp == (440, 300):
                check(f['shown'], f'{style} 440x300: caption hidden where the body fits with it')
            elif not f['shown']:
                yielded.append(style)
    check('twin' in yielded, f'precondition: Twin at 300x200 with a title should need the caption\'s room (yielded {yielded})')
    # formats: a shared segment format is kept, mismatched formats fall back to neutral numbers
    same = bind([('segment1', [1, 2], 'A', '0.00'), ('segment2', [1, 2], 'B', '0.00')])
    mixed = bind([('segment1', [1, 2], 'A', '$#,0'), ('segment2', [1, 2], 'B', '0.0%')])
    check(same.get('format') == '0.00' and mixed.get('format') is None, f"formats same {same.get('format')!r} mixed {mixed.get('format')!r}")
    return f'{n} renders (3 styles x light/dark/hc x narrow/wide, unit "t") caption "Ranked by: Avg Total Time" visible + tooltip + description; legend amounts carry no measure name; fallbacks Segment 2 / Total; three-segment and duplicate-name expressions; formats same kept, mixed neutral'


# ─── G05 ────────────────────────────────────────────────────────────

COUNT_JS = """() => { const P = Element.prototype, rc = P.replaceChildren; window.__draws = 0;
  P.replaceChildren = function (...a) { if (this.classList && this.classList.contains('tb-abc')) window.__draws++; return rc.apply(this, a); }; }"""


def rows_n(n, equal=False):
    return [{'category': f'item {i:05d}', 'total': 7 if equal else (n - i) * 3 + 1} for i in range(n)]


@case('G05', 'cost guard at 30,000 rows (no timing): identity keys O(n), at most shed+1 body draws per update (+1 for a Rows height step), DOM bounded by the row limit')
def g05(rig):
    out = []
    n = 30000
    for label, data, style, limit, node_cap, draw_cap, vp in (
            # fix round 4 (item 1): Rows also sheds by height, so a card too short for 500 rows adds ONE draw at
            # the lowered row count (the chrome ladder's 2 draws at 500 rows, then 1 at what fits): cap 2 -> 3
            # fix round 7 (review 7 F2): a Rows layout that folded rows by height also lays out the levels without
            # tracks (4) and without Share figures (5), each a full-limit draw plus one height step (+2 each), and
            # lays the winner out again when it was not the last drawn (+2): measured 9 per update, cap 3 -> 9
            # tail round: the winner is drawn again once from its recorded layout (not fitted again from 500 rows) and
            # a list already compact by its width skips the level-1 redraw: measured 7 per update, cap 9 -> 7
            ('rows/500 distinct', rows_n(n), 'rows', 500, 9 * 500 + 120, 7, 'narrow'),
            ('rows/6 equal', rows_n(n, True), 'rows', 6, 200, 2, 'narrow'),
            ('split distinct', rows_n(n), 'split', 6, 200, 5, 'narrow'),
            ('twin equal', rows_n(n, True), 'twin', 6, 200, 6, 'narrow'),
            # fix round 4: a card below every style's minimum (160x70) runs the whole ladder, the notices'
            # short form and the ladder again, and still overflows, so the scrollbar-reserve step runs:
            # per fit at most maxShed + 1 draws (+1 Rows height step), two fits (rows 2 x 6, twin 2 x 8)
            # fix round 7 (review 7 F2): + the level-5 candidate (4 draws: its own ladder and short notices) and the
            # original laid out again when it wins the tie (6): measured 22 per update, cap 12 -> 22
            # tail round (same two changes): measured 15 per update, cap 22 -> 15
            ('rows/500 below minimum', rows_n(n), 'rows', 500, 200, 15, (160, 70)),
            ('twin below minimum', rows_n(n, True), 'twin', 6, 200, 16, (160, 70))):
        p = rig.mount(data, abc_objects(style, abcSettings={'rowLimit': limit}), vp=vp, before=COUNT_JS)
        healthy(p)
        r = rig.page.evaluate("""() => { const r = TBH.instances.host.receipts;
          return { keys: r.keyCalls, builds: r.idBuilds, updates: r.started, draws: window.__draws,
                   nodes: document.querySelectorAll('.tb-abc-layer *').length }; }""")
        check(r['keys'] is not None and r['builds'] is not None, f'harness lacks key counters {r}')
        per = r['updates'] or 1
        # one identity key per category per update (plus the drawn marks' own lookups), never per comparison
        check(r['keys'] <= per * (n + 4 * limit + 50), f'{label}: {r["keys"]} getKey calls over {per} updates for {n} rows')
        check(r['builds'] <= per * (n + 4 * limit + 50), f'{label}: {r["builds"]} selection ids built over {per} updates')
        check(r['nodes'] <= node_cap, f'{label}: {r["nodes"]} layer nodes (cap {node_cap})')
        check(r['draws'] <= per * draw_cap, f'{label}: {r["draws"]} body draws over {per} updates (cap {draw_cap} per update)')
        out.append(f'{label}: keys {r["keys"]}, ids {r["builds"]}, draws {r["draws"]} / {per} updates, {r["nodes"]} nodes')
    return '; '.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--json', default='')
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(',') if x.strip()}
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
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
    print(f'FIX2 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
