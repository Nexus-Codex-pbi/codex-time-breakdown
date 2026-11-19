#!/usr/bin/env python3
"""Fix round 6 named cases (ABC mode only): independent review 6 at 32c6575. Each case was run red against 32c6575
before its fix (tests/README.md, fix round 6). Finding 1 (a share of 0.05% to 0.1% printed "0.0%") is in K02
(tests/fix5_tests.py), beside the other tiny-share bounds.

  L01 F2  every piece of text is whole or absent at the small sizes the review found cut (120x80, 160x100), across
          120x80 .. 200x150 and taller-than-wide tiles: every style, title on/off, padding default/0/16/32, light,
          dark and high contrast, STANDARDS mode with real scrollbars. No text cut on either axis by a clip edge
          (text cut only by a body that scrolls, where it is ordinary scroll content); the body never overflows
          sideways; a vertical scrollbar only where main (ABC off) scrolls the same card
  L02 F3  a non-zero concentration multiple under 0.005 reads "<0.01×" (the review's 0.0018), never "0.00×", in the
          class tooltip and accessible name and the Twin multiple
  L03 F4a the explanatory state counts the LAYER's overflow, not only its own text box: a state whose text fits its box
          while the layer (title, notices) overflows takes a shorter level instead of scrolling
  L04 F4b a negative segment smaller than one in magnitude (-0.3) rejects the classification like -2 does

  python3 tests/fix6_tests.py [--only L01] [--json OUT]
L01 and L03 render in standards mode (they set TB_DOCTYPE=1 for themselves and their workers); L02 and L04 follow
TB_DOCTYPE like every other suite. TB_WORKERS bounds L01's Chrome pool (f4.worker_count()).
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
import fix4_tests as f4  # noqa: E402
import fix5_tests as f5  # noqa: E402
from abc_fixtures import abc_objects  # noqa: E402

check, Fail, healthy = at.check, at.Fail, at.healthy
STR = render.strings()
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


# ─── L01 F2: text whole or absent at the small sizes ─────────────────

# Every visible text rect against every clipping ancestor on BOTH axes (fix4's SCAN reads the vertical axis only).
# An element's own ellipsis is a clamp, not a cut. Also: the body's sideways overflow and the scrollers.
SCAN_XY = r'''() => {
  const host = document.getElementById('host');
  const hostR = host.getBoundingClientRect();
  const layer = host.querySelector('.tb-abc-layer');
  if (!layer) return {noLayer: true};
  const body = layer.querySelector('.tb-abc');
  const hidden = el => { for (let e = el; e && e !== host; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return true;
      if (e.classList.contains('tb-abc-sr')) return true; } return false; };
  const clipBox = el => { let x0 = hostR.left, y0 = hostR.top, x1 = hostR.right, y1 = hostR.bottom;
    for (let e = el; e && e !== host; e = e.parentElement) { const cs = getComputedStyle(e);
      if (e === el && cs.textOverflow === 'ellipsis') continue;
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') { const r = e.getBoundingClientRect();
        const l = r.left + e.clientLeft, t = r.top + e.clientTop;
        if (cs.overflowX !== 'visible') { x0 = Math.max(x0, l); x1 = Math.min(x1, l + e.clientWidth); }
        if (cs.overflowY !== 'visible') { y0 = Math.max(y0, t); y1 = Math.min(y1, t + e.clientHeight); } } }
    return {x0, y0, x1, y1}; };
  const cutX = [], cutY = [], off = [];
  const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT);
  let texts = 0;
  for (let n; (n = walker.nextNode());) {
    if (!n.textContent.trim() || hidden(n.parentElement)) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    const c = clipBox(n.parentElement);
    const pe = n.parentElement, pcs = getComputedStyle(pe);
    // an element's own ellipsis clamps its text to its box: the range still reports the natural width
    const own = pcs.textOverflow === 'ellipsis' && pcs.overflowX !== 'visible' ? pe.getBoundingClientRect() : null;
    for (const r0 of Array.from(rg.getClientRects())) {
      const r = own ? {left: Math.max(r0.left, own.left), right: Math.min(r0.right, own.right), top: r0.top, bottom: r0.bottom, width: r0.width, height: r0.height} : r0;
      if (r.width <= 0.5 || r.height <= 0.5) continue;
      texts++;
      const s = `'${n.textContent.trim().slice(0, 24)}' [${r.left.toFixed(1)},${r.top.toFixed(1)},${r.right.toFixed(1)},${r.bottom.toFixed(1)}] clip [${c.x0.toFixed(1)},${c.y0.toFixed(1)},${c.x1.toFixed(1)},${c.y1.toFixed(1)}]`;
      if (r.right <= c.x0 + 0.5 || r.left >= c.x1 - 0.5 || r.bottom <= c.y0 + 0.5 || r.top >= c.y1 - 0.5) { off.push(s); continue; }
      if (r.left < c.x0 - 0.5 || r.right > c.x1 + 0.5) cutX.push(s);
      if (r.top < c.y0 - 0.5 || r.bottom > c.y1 + 0.5) cutY.push(s);
    }
  }
  const sb = e => e ? {barV: e.offsetWidth - e.clientWidth, barH: e.offsetHeight - e.clientHeight,
                       overY: e.scrollHeight - e.clientHeight, overX: e.scrollWidth - e.clientWidth} : null;
  return {texts, cutX, cutY, off, body: sb(body), layer: sb(layer), mode: document.compatMode,
          state: !!layer.querySelector('.tb-abc-state'), rows: (layer.querySelector('.tb-abc-rows') || {}).className || null,
          rowNums: layer.querySelectorAll('.tb-abc-rows .tb-abc-row .tb-abc-num').length};
}'''

# main's scroller for the same card with ABC off (the legacy identity suites prove head == main with ABC off)
LEGACY_SCROLL = r'''() => { const sc = document.querySelector('.time-breakdown-scroll');
  return sc ? {barV: sc.offsetWidth - sc.clientWidth, overY: sc.scrollHeight - sc.clientHeight} : null; }'''

SMALL_SIZES = [(w, h) for w in (120, 140, 160, 180, 200) for h in (80, 100, 120, 150)]
TALL_SIZES = [(100, 240), (120, 200), (120, 320), (140, 260), (160, 240), (160, 400), (180, 320), (200, 480)]
SWEEP_DATA = {
    'review6': (f5.REVIEW6_ROWS, {'formats': {'total': '0.00'}}),
    'depots': (f4.DEPOTS, {}),
    'excluded': ([{'category': 'Harbour', 'total': 100}, {'category': 'Ridge', 'total': None}], {}),
    'long': ([{'category': 'Extraordinarily long depot name number one', 'total': 900},
              {'category': 'Another rather long category label', 'total': 80},
              {'category': 'Short', 'total': 20}], {'names': {'total': f5.LONG}}),
}
SWEEP_CONFIGS = [('light', True, None), ('light', False, (0, 0, 0, 0)), ('light', True, (16, 16, 16, 16)),
                 ('light', False, (32, 32, 32, 32)), ('dark', True, (32, 32, 32, 32)), ('hc', False, None)]


def sweep_jobs():
    for d in SWEEP_DATA:
        for style in ('rows', 'split', 'twin'):
            for size in SMALL_SIZES + TALL_SIZES:
                for theme, title, pad in SWEEP_CONFIGS:
                    yield d, style, size, theme, title, pad


# TB_FAILFAST=1 (set by fix6_mutations.sh): the sweep stops at its first bad render, every worker, so a mutant run
# fails in seconds instead of rendering all 2016 cases. The case still fails on an assertion naming that render.
FAILFAST = os.environ.get('TB_FAILFAST') == '1'
FAILFAST_MARK = 'fix6-l01-failfast'


def _sweep_chunk(chunk):
    os.environ['TB_DOCTYPE'] = '1'
    out = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        rig = at.Rig(browser, render.OUT_ROOT / 'bundle' / 'visual.js')
        legacy = {}
        stop = render.OUT_ROOT / FAILFAST_MARK
        for idx, (d, style, size, theme, title, pad) in chunk:
            if FAILFAST and stop.exists():
                break
            rows, extra = SWEEP_DATA[d]
            name = f4.name_of(d, style, size, theme, title, pad)
            try:
                objs = f4.objects_for(style, title, pad)
                p = rig.mount(rows, objs, theme=theme, vp=size, **extra)
                res = {'scan': rig.page.evaluate(SCAN_XY),
                       'health': [] if (not p['pageErrors'] and not p['failed'] and p['finished'] == p['started'] > 0) else
                       [f"errors {p['pageErrors'][:1]} failed {p['failed'][:1]} events {p['started']}/{p['finished']}"]}
                s = res['scan']
                scrolls = any(s[k] and (s[k]['barV'] > 0 or s[k]['overY'] > 1) for k in ('body', 'layer'))
                if scrolls:
                    key = (d, size, theme, title, pad)
                    if key not in legacy:
                        lobjs = {k: v for k, v in objs.items() if k not in ('displayMode', 'abcSettings')}
                        rig.mount(rows, lobjs, theme=theme, vp=size, **extra)
                        legacy[key] = rig.page.evaluate(LEGACY_SCROLL)
                    res['legacy'] = legacy[key]
            except Exception as e:  # reported as a render error by the case, never skipped
                res = {'error': f'{type(e).__name__}: {e}'}
            finally:
                rig.close()
            out[idx] = (name, res)
            if FAILFAST and ('error' in res or sweep_problems(res)):
                stop.write_text(name + '\n')
                break
        browser.close()
    return out


def sweep_problems(res):
    s, probs = res['scan'], list(res['health'])
    if s.get('noLayer'):
        return ['no ABC layer']
    if s['mode'] != 'CSS1Compat':
        probs.append(f"document mode {s['mode']}")
    body_scrolls = bool(s['body'] and (s['body']['barV'] > 0 or s['body']['overY'] > 1))
    if s['cutX']:
        probs.append(f"text cut sideways {len(s['cutX'])}: {s['cutX'][0]}")
    if (s['cutY'] or s['off']) and not body_scrolls:
        probs.append(f"text cut or hidden without a scroller: {(s['cutY'] or s['off'])[0]}")
    for k in ('body', 'layer'):
        if s[k] and (s[k]['barH'] > 0):
            probs.append(f'{k} shows a horizontal scrollbar ({s[k]["barH"]}px)')
    if s['body'] and s['body']['overX'] > 0:
        probs.append(f"body overflows sideways by {s['body']['overX']}px (hidden content)")
    # level 5 (figureless) is chip and name only: a Share figure left in the row wraps whole onto a line of its own,
    # which the cut checks cannot see
    if 'figureless' in (s.get('rows') or '') and s.get('rowNums'):
        probs.append(f"figureless Rows level still shows {s['rowNums']} Share figures")
    if 'legacy' in res:
        lg = res['legacy']
        if not lg or not (lg['barV'] > 0 or lg['overY'] > 1):
            probs.append(f'a scrollbar main does not show (main {lg}; body {s["body"]}, layer {s["layer"]})')
    return probs


@case('L01', 'text whole or absent at 120x80 .. 200x150 and taller-than-wide tiles, every style, real scrollbars: no sideways cut or overflow, no new scrollbar against main')
def l01(rig):
    from multiprocessing import get_context
    jobs = list(enumerate(sweep_jobs()))
    (render.OUT_ROOT / FAILFAST_MARK).unlink(missing_ok=True)
    workers = f4.worker_count()
    chunks = [jobs[i::workers] for i in range(workers)]
    with get_context('spawn').Pool(workers) as pool:
        parts = pool.map(_sweep_chunk, [c for c in chunks if c])
    by = {}
    for part in parts:
        by.update(part)
    bad, scrolled, levels = [], 0, {}
    for k in sorted(by):
        name, res = by[k]
        if 'error' in res:
            raise RuntimeError(f'{name}: render error {res["error"]}')
        if 'legacy' in res:
            scrolled += 1
        cls = res['scan'].get('rows') or ''
        if cls:
            lv = 'figureless' if 'figureless' in cls else 'bare' if 'bare' in cls else 'tracks'
            levels[lv] = levels.get(lv, 0) + 1
        probs = sweep_problems(res)
        if probs:
            bad.append(f'{name}: {probs[0]}')
    (render.OUT_ROOT / 'fix6-l01.json').write_text(json.dumps({'bad': bad, 'renders': [by[k] for k in sorted(by)]}) + '\n')
    check(not bad, f'{len(bad)}/{len(by)} renders bad; first: {bad[:4]}')
    return (f'{len(by)} standards-mode renders: no text cut sideways, no sideways overflow, no horizontal scrollbar; '
            f'{scrolled} scroll vertically, each where main scrolls the same card; Rows levels {dict(sorted(levels.items()))}')


# ─── L02 F3: the multiple's lower bound ──────────────────────────────

MULT_TOKEN = re.compile(r'[<>]?\d+(?:\.\d+)?×')


@case('L02', 'a non-zero concentration multiple under 0.005 reads "<0.01×", never "0.00×" (tooltip, accessible name, Twin)')
def l02(rig):
    tip_mult = STR['Abc_Tip_Multiple']
    seen = []
    overlay = {'abcSettings': {'aCut': 79.9, 'bCut': 99.9}}
    for style in ('split', 'twin', 'rows'):
        p = rig.mount(f5.REVIEW6_CLASSES, render.deep_merge(abc_objects(style), overlay), vp=(800, 500), formats={'total': '0.00'})
        healthy(p)
        where = f'review6 classes {style}'
        texts = [rig.page.locator('.tb-abc').inner_text()] + rig.page.evaluate(f5.ACCESSIBLE_JS)
        c_mult = None
        for m, items in f5.tooltips(rig, p['marks']):
            d = dict(items)
            texts += [f'{k}: {v}' for k, v in items]
            if m['data'].get('abcKind') == 'class' and m['data'].get('abcClass') == 'C':
                c_mult = d.get(tip_mult)
        for t in texts:
            check('0.00×' not in MULT_TOKEN.findall(t), f'{where}: a non-zero multiple reads 0.00× in {t[:160]!r}')
        if style != 'rows':
            # class C: value share 6/10000 over item share 1/3 = 0.0018
            check(c_mult == '<0.01×', f'{where}: class C multiple {c_mult!r}, want "<0.01×" (exact 0.0018)')
        seen.append(f'{style} C {c_mult}')
    got = at.pure([{'fn': 'multiple', 'args': [v, 'n/a']} for v in (0.0018, 0.0049, 0.005, 0, 0.5, 1.5, None)])
    check(got == ['<0.01×', '<0.01×', '0.01×', '0.00×', '0.50×', '1.5×', 'n/a'], f'multiple {got}')
    return f'{"; ".join(seen)}; pure {got}'


# ─── L03 F4a: the state's fit reads the layer ────────────────────────

# The review's survivor needs a state whose text fits its own border box while the layer overflows. The state box
# cannot shrink below its 20px insets (level 0), so where the room left under the title is under 40px a ONE-line
# message (blank Totals, short measure name: "No numeric Total readings to classify.") still sits inside the box while
# the box hangs past the layer's bottom. A height sweep crosses that band at every padding. It starts at 48px: at 40
# and 44px (title on; 40px with it off) not even the short message fits and the layer scrolls or cuts a line, the
# same 12 renders at 32c6575 and at fix round 6 (open: a floor below every level, not review 6's survivor).
L03_ROWS = [{'category': 'Harbour', 'total': None}, {'category': 'Ridge', 'total': None}]
L03_JOBS = [((w, h), title, pad) for w in (320, 420) for h in range(48, 141, 4) for title in (True, False)
            for pad in (None, (16, 16, 16, 16))]


@case('L03', 'an explanatory state whose own text fits its box while the layer overflows takes a shorter level: the layer never scrolls')
def l03(rig):
    saved = os.environ.get('TB_DOCTYPE')
    os.environ['TB_DOCTYPE'] = '1'
    try:
        return _l03(rig)
    finally:
        if saved is None:
            os.environ.pop('TB_DOCTYPE', None)
        else:
            os.environ['TB_DOCTYPE'] = saved


def _l03(rig):
    bad, n, levels = [], 0, {}
    for size, title, pad in L03_JOBS:
        p = rig.mount(L03_ROWS, f4.objects_for('rows', title, pad), vp=size)
        healthy(p)
        scan = rig.page.evaluate(f4.SCAN)
        st = rig.page.evaluate(f5.STATE_JS)
        n += 1
        where = f'{size[0]}x{size[1]} pad {pad} title {title}'
        if not st:
            bad.append(f'{where}: no state')
            continue
        if st['mode'] != 'CSS1Compat':
            bad.append(f"{where}: mode {st['mode']}")
        lv = 'short' if st['short'] is not None else 'full'
        levels[lv] = levels.get(lv, 0) + 1
        lay = scan['layer']
        if lay and (lay['bar'] > 0 or lay['over'] > 0):
            bad.append(f"{where}: the layer scrolls (bar {lay['bar']}, over {lay['over']}) at the {lv} message")
        for k in ('halfText', 'offText'):
            if scan[k]:
                bad.append(f'{where}: {k} {scan[k][0]}')
    check(not bad, f'{len(bad)}/{n} bad: {bad[:4]}')
    return f'{n} standards-mode blank-Totals state renders, 48..140 px tall: the layer never scrolls ({levels})'


# ─── L04 F4b: a fractional negative segment ──────────────────────────

@case('L04', 'a negative segment of -0.3 rejects the classification (the negative-segment state), like -2')
def l04(rig):
    seen = []
    for neg in (-0.3, -2, -1e-9):
        rows = [{'category': 'Harbour', 's1': neg, 's2': 3}, {'category': 'Ridge', 's1': 4, 's2': 1}]
        p = rig.mount(rows, abc_objects('rows'), vp=(720, 400))
        healthy(p)
        st = rig.page.evaluate(f5.STATE_JS)
        check(st is not None, f's1 = {neg}: no explanatory state; the row was classified')
        want = STR['Abc_State_NegativeSegmentOne'].split('(')[0]
        check(st['full'].startswith(want), f's1 = {neg}: state {st["full"]!r}, want the negative-segment state {want!r}')
        check(not rig.page.locator('.tb-abc-rows').count(), f's1 = {neg}: class rows drawn beside the state')
        seen.append(f'{neg}: {st["full"][:60]!r}')
    return '; '.join(seen)


class LazyBrowser:
    """The runner's own Chrome, launched on first use: L01 renders in its worker pool only, so while it runs the pool's
    TB_WORKERS Chrome instances are the only ones (TB_WORKERS=2 keeps the whole run at two)."""
    def __init__(self, runner):
        self.runner, self.browser = runner, None

    def __getattr__(self, name):
        if self.browser is None:
            self.browser = self.runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                                       ignore_default_args=['--hide-scrollbars'])
        return getattr(self.browser, name)

    def close(self):
        if self.browser is not None:
            self.browser.close()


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
    print(f'FIX6 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
