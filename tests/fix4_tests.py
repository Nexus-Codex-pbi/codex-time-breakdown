#!/usr/bin/env python3
"""Fix round 4 named cases (ABC mode only). Each case was run red against d138ae0 before its fix.

  H01 item 1  height shed: no half-drawn text, row or mark at 200x150 .. 720x400, title on/off, padding 0/16/32
              (and the default), light / dark / high contrast, Chrome run WITH real scrollbars; no vertical
              scroll and no scrollbar in the ABC layer; every visible box lies inside the card
  H02 item 1  what the shed hides stays reachable: Rows keeps one fold per class with members left (the
              "N more" rows always show) and every category is selectable through an item or a fold; Twin
              keeps one mark per class and Split one tab stop per class; every class figure stays in the
              tooltip and the accessible name; Tab reaches every mark and focus never lands outside the card

  python3 tests/fix4_tests.py [--only H01] [--json OUT]
Rendered with Chrome's scrollbars ON (Playwright's default --hide-scrollbars removed), so a classic
scrollbar that takes width or a body that scrolls shows up as it would in Power BI Desktop.
"""
import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402

check, Fail, healthy = at.check, at.Fail, at.healthy
STR = render.strings()
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


# The review's fixture (tbr3_abc_layout.py): 14 named depots ranked by a Total.
DEPOTS = [{'category': n, 'total': v} for n, v in zip(
    ['North Depot', 'South Depot', 'East Yard', 'West Yard', 'Harbour', 'Airport', 'Central', 'Ridge', 'Valley',
     'Lakeside', 'Hills', 'Coast', 'Plains', 'Forest'],
    [420, 300, 180, 120, 90, 60, 45, 30, 22, 15, 10, 6, 3, 1])]
SIZES = [(200, 150), (240, 160), (300, 200), (360, 240), (440, 300), (720, 400)]
PADS = [None, (0, 0, 0, 0), (16, 16, 16, 16), (32, 32, 32, 32)]

# Every painted box in the ABC layer must lie inside the card and inside every clipping ancestor.
# A box that crosses the clip edge is half drawn; one wholly past it is drawn nowhere yet still in the
# layout (a mark there is a tab stop the user cannot see). The scroller must not scroll or show a bar.
SCAN = r'''() => {
  const host = document.getElementById('host');
  const hostR = host.getBoundingClientRect();
  const layer = host.querySelector('.tb-abc-layer');
  if (!layer) return {noLayer: true};
  const body = layer.querySelector('.tb-abc');
  const hidden = el => { for (let e = el; e && e !== host; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return true;
      if (e.classList.contains('tb-abc-sr')) return true; } return false; };
  const clipBox = el => { let x0 = hostR.left, y0 = hostR.top, x1 = hostR.right, y1 = hostR.bottom;
    for (let e = el.parentElement; e && e !== host; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') { const r = e.getBoundingClientRect();
        const l = r.left + e.clientLeft, t = r.top + e.clientTop;
        if (cs.overflowX !== 'visible') { x0 = Math.max(x0, l); x1 = Math.min(x1, l + e.clientWidth); }
        if (cs.overflowY !== 'visible') { y0 = Math.max(y0, t); y1 = Math.min(y1, t + e.clientHeight); } } }
    return {x0, y0, x1, y1}; };
  const short = e => `${(e.className && e.className.baseVal === undefined ? e.className : 'node').split(' ')[0] || e.tagName} '${(e.textContent || '').trim().slice(0, 24)}'`;
  const halfText = [], offText = [], halfBox = [], offBox = [];
  const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT);
  let texts = 0;
  for (let n; (n = walker.nextNode());) {
    if (!n.textContent.trim() || hidden(n.parentElement)) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    const c = clipBox(n.parentElement);
    for (const r of Array.from(rg.getClientRects())) {
      if (r.width <= 0.5 || r.height <= 0.5) continue;
      texts++;
      const s = `'${n.textContent.trim().slice(0, 24)}' [${r.top.toFixed(1)},${r.bottom.toFixed(1)}] clip [${c.y0.toFixed(1)},${c.y1.toFixed(1)}]`;
      if (r.bottom <= c.y0 + 0.5 || r.top >= c.y1 - 0.5) offText.push(s);
      else if (r.top < c.y0 - 0.5 || r.bottom > c.y1 + 0.5) halfText.push(s);
    }
  }
  let boxes = 0;
  layer.querySelectorAll('*').forEach(e => {
    if (hidden(e)) return;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;
    boxes++;
    const c = clipBox(e);
    const s = `${short(e)} [${r.top.toFixed(1)},${r.bottom.toFixed(1)}] clip [${c.y0.toFixed(1)},${c.y1.toFixed(1)}]`;
    if (r.bottom <= c.y0 + 0.5 || r.top >= c.y1 - 0.5) offBox.push(s);
    else if (r.top < c.y0 - 0.5 || r.bottom > c.y1 + 0.5) halfBox.push(s);
  });
  const sb = e => e ? {bar: e.offsetWidth - e.clientWidth, over: e.scrollHeight - e.clientHeight} : null;
  const marks = Array.from(layer.querySelectorAll('.tb-abc-mark')).filter(e => !hidden(e)).length;
  const state = layer.querySelector('.tb-abc-state');
  return {texts, boxes, marks, halfText, offText, halfBox, offBox, body: sb(body), layer: sb(layer),
          state: state ? state.textContent : null, style: body ? body.className : null};
}'''


def objects_for(style, title, pad):
    objs = abc_objects(style)
    objs['titleSettings'] = {'showTitle': True, 'titleText': 'Workload by depot'} if title else {'showTitle': False}
    if pad is not None:
        objs['contentPadding'] = dict(zip(('top', 'right', 'bottom', 'left'), pad))
    return objs


def mount(rig, rows, objs, theme, size):
    p = rig.mount(rows, objs, theme=theme, vp=size)
    healthy(p)
    return p


def problems_of(scan):
    out = []
    for k in ('halfText', 'offText', 'halfBox', 'offBox'):
        if scan[k]:
            out.append(f"{k} {len(scan[k])}: {scan[k][0]}")
    for k in ('body', 'layer'):
        if scan[k] and (scan[k]['bar'] > 0 or scan[k]['over'] > 1):
            out.append(f"{k} scrolls: bar {scan[k]['bar']}px, overflow {scan[k]['over']}px")
    if scan.get('state'):
        out.append(f"state instead of a body: {scan['state']}")
    return out


def matrix():
    for style in ('split', 'rows', 'twin'):
        for size in SIZES:
            for theme in ('light', 'dark', 'hc'):
                for title in (True, False):
                    for pad in PADS:
                        yield DEPOTS, 'depots', style, size, theme, title, pad
            # the 40-row long-tail fixture (long names), light, title on, every padding
            for pad in PADS:
                yield pareto_rows(), 'pareto', style, size, 'light', True, pad


def name_of(fx, style, size, theme, title, pad):
    return f"{fx}_{style}_{size[0]}x{size[1]}_{theme}_{'T' if title else 'noT'}_{'def' if pad is None else pad[0]}"


def scan_jobs(jobs, workers=6):
    """Render and SCAN each (rows, fx, style, size, theme, title, pad) job in `workers` processes, each with
    its own Chrome (scrollbars on). Returns [(name, scan or {'error': text}, page errors)] in job order."""
    from multiprocessing import get_context
    chunks = [jobs[i::workers] for i in range(workers)]
    with get_context('spawn').Pool(workers) as pool:
        parts = pool.map(_scan_chunk, [(i, c) for i, c in enumerate(chunks) if c])
    by = {}
    for part in parts:
        by.update(part)
    return [by[k] for k in sorted(by)]


def _scan_chunk(arg):
    _, chunk = arg
    out = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        rig = at.Rig(browser, render.OUT_ROOT / 'bundle' / 'visual.js')
        for idx, (rows, fx, style, size, theme, title, pad) in chunk:
            name = name_of(fx, style, size, theme, title, pad)
            try:
                p = rig.mount(rows, objects_for(style, title, pad), theme=theme, vp=size)
                scan = rig.page.evaluate(SCAN)
                scan['health'] = [] if (not p['pageErrors'] and not p['failed'] and p['finished'] == p['started'] > 0) else \
                    [f"errors {p['pageErrors'][:1]} failed {p['failed'][:1]} events {p['started']}/{p['finished']}"]
            except Exception as e:  # reported as a render error by the case, never skipped
                scan = {'error': f'{type(e).__name__}: {e}'}
            finally:
                rig.close()
            out[idx] = (name, scan)
        browser.close()
    return out


@case('H01', 'height shed: nothing half drawn or below the card edge, no scroll, real scrollbars on')
def h01(rig):
    jobs = list(enumerate(matrix()))
    results = scan_jobs(jobs)
    bad, counts = [], {'halfText': 0, 'offText': 0, 'halfBox': 0, 'offBox': 0, 'scroll': 0}
    for name, scan in results:
        if 'error' in scan:
            raise RuntimeError(f'{name}: render error {scan["error"]}')
        probs = list(scan['health'])
        if scan.get('noLayer'):
            probs.append('no ABC layer')
        else:
            if scan['marks'] < 3:
                probs.append(f"only {scan['marks']} visible marks")
            for k in ('halfText', 'offText', 'halfBox', 'offBox'):
                counts[k] += bool(scan[k])
            counts['scroll'] += any(scan[k] and (scan[k]['bar'] > 0 or scan[k]['over'] > 1) for k in ('body', 'layer'))
            probs += problems_of(scan)
        if probs:
            bad.append(f"{name}: {probs[0]}")
    n = len(results)
    summary = f"{n} renders: half text {counts['halfText']}, text below edge {counts['offText']}, half box {counts['halfBox']}, box below edge {counts['offBox']}, scrolls {counts['scroll']}"
    check(not bad, f"{len(bad)}/{n} renders bad ({summary}); first: {bad[:4]}")
    return summary


TAB_JS = """() => { const a = document.activeElement; if (!a || !a.classList || !a.classList.contains('tb-abc-mark')) return null;
  const marks = Array.from(document.querySelectorAll('.tb-abc-mark')); const r = a.getBoundingClientRect();
  const h = document.getElementById('host').getBoundingClientRect();
  return { i: marks.indexOf(a), inside: r.top >= h.top - 0.5 && r.bottom <= h.bottom + 0.5 && r.left >= h.left - 0.5 && r.right <= h.right + 0.5,
           rect: [Math.round(r.top), Math.round(r.bottom)] }; }"""


@case('H02', 'what the height shed hides stays reachable: folds always show, every category selectable, figures in tooltip and name, Tab reaches every mark inside the card')
def h02(rig):
    tip_items, tip_value, tip_mult = STR['Abc_Tip_Items'], STR['Abc_Tip_Value'], STR['Abc_Tip_Multiple']
    out, n = [], 0
    levels = {}
    for style in ('split', 'rows', 'twin'):
        for size in ((200, 150), (240, 160), (300, 200), (440, 300), (720, 400)):
            for theme in ('light', 'hc'):
                for fx, rows in (('depots', DEPOTS), ('pareto', pareto_rows())):
                    if fx == 'pareto' and (style != 'rows' or theme != 'light'):
                        continue
                    where = f'{fx} {style} {size[0]}x{size[1]} {theme}'
                    p = mount(rig, rows, objects_for(style, True, None), theme, size)
                    n += 1
                    marks = p['marks']
                    stops = [i for i, m in enumerate(marks) if m['tab'] == 0 and m['role'] == 'button']
                    model = at.ref_model(rows)
                    populated = {c for c in 'ABC' if any(r['cls'] == c for r in model['rows'])}
                    # every class keeps a tab stop whose accessible name carries its figures
                    if style in ('split', 'twin'):
                        cls_stops = {at.mark_class(marks[i]) for i in stops if marks[i]['data'].get('abcKind') == 'class'}
                        check(cls_stops == populated, f'{where}: class tab stops {sorted(cls_stops)}, classes {sorted(populated)}')
                        for i in stops:
                            lab = marks[i]['label'] or ''
                            check(all(k in lab for k in (tip_items, tip_value, tip_mult)), f'{where}: accessible name lacks a class figure: {lab!r}')
                    # every category stays selectable through an item row or its class's fold
                    by, records = at.selections_by_class(rig, p)
                    keys = set()
                    for _, ks in records:
                        keys.update(ks)
                    check(keys == set(at.keys(range(len(rows)))), f'{where}: marks select {len(keys)} of {len(rows)} categories')
                    if style == 'rows':
                        kinds = [m['data'].get('abcKind') for m in marks]
                        items = kinds.count('item')
                        folds = {at.mark_class(m) for m in marks if m['data'].get('abcKind') == 'fold'}
                        want_folds = {r['cls'] for r in model['rows'][items:]}
                        check(folds == want_folds, f'{where}: folds {sorted(folds)} with {items} item rows, expected {sorted(want_folds)}')
                        levels.setdefault(style, []).append(items)
                    # focus opens the tooltip with every figure; Tab reaches every stop, each inside the card
                    for i in stops:
                        tip = rig.act(i, 'focus')['tip']
                        check(len(tip) == 1 and len(tip[0]['items']) >= 3, f'{where}: focus on mark {i} opened tooltip {tip!r:.120}')
                        if marks[i]['data'].get('abcKind') == 'class':
                            names = {k for k, _ in tip[0]['items']}
                            check({tip_items, tip_value, tip_mult} <= names, f'{where}: class tooltip lacks a figure: {sorted(names)}')
                    rig.page.evaluate('document.activeElement && document.activeElement.blur()')
                    seen = []
                    for _ in range(len(stops) + 2):
                        rig.page.keyboard.press('Tab')
                        t = rig.page.evaluate(TAB_JS)
                        if t:
                            check(t['inside'], f'{where}: focus on mark {t["i"]} at {t["rect"]} is outside the card')
                            if t['i'] not in seen:
                                seen.append(t['i'])
                    check(sorted(seen) == stops, f'{where}: Tab reached marks {sorted(seen)}, tab stops {stops}')
                    scan = rig.page.evaluate(SCAN)
                    check(not problems_of(scan), f'{where}: {problems_of(scan)[:1]}')
    return f"{n} renders: every class a tab stop with its figures, every category selectable, Tab inside the card; Rows item rows per render {levels.get('rows')}"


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
    print(f'FIX4 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
