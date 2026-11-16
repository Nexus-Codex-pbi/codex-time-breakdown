#!/usr/bin/env python3
"""Fix round 1 named cases (#1140 review, disposition FIX). Each case was written red against
9078ac4 before its fix. Q01-Q10 are the findings F1-F10; Q11-Q13 the test items (surviving
mutants, decimal boundary cases); Q14 the ABC class palette decision.

  Q01 F1   padding is measured inside the border and card-signature strokes: at padding 0 the
           content touches the stroke and no text sits under it (ABC 3 styles + legacy, light/hc,
           300x200 / 440x300 / 720x400, padding 0 and 40/0/4/30, border 3); default padding with
           border 3 and 8 renders the legacy DOM and PNG of the pre-padding head
  Q02 F2   the ABC body never scrolls where its minimum layout fits (reviewer matrix sizes
           300x200 and up, short/long names, light/hc, hidden AND real scrollbars); where it truly
           cannot fit (200x150) it scrolls vertically only, inside the padded box, with no text
           under a stroke
  Q03 F3   padding yields before the content changes state: padding 32 shows the same texts in
           the same roles as the default padding at 440x300 and 300x520, never scrolls where the
           default does not, and applies in full where there is room (720x400)
  Q04 F4   the legacy Y-axis title never overlaps a category label or leaves the card (category
           font 12-36, left padding 0/4/8)
  Q05 F5   every displayed set of class percentages totals exactly 100.0 (largest remainder,
           ties to the earlier class); bar segments keep their exact widths
  Q06 F6   one item reads "1 item" in the Twin footer
  Q07 F7   finite segments whose sum overflows are excluded with their own wording
  Q08 F8   the legacy empty state centres in the padded box including the bottom side (and
           horizontally); at the defaults it is the pre-padding head's DOM
  Q09 F9   a class outline override is validated like the fill (#rrggbb only)
  Q10 F10  Split Share Bars has one tab stop per class carrying every figure; every Abc_ resource
           key is used by the source
  Q11      tooltip hides on mouseleave; aria-pressed follows the selection (surviving mutants)
  Q12      decimal-boundary classifier cases agree with exact decimal arithmetic, in production
           and in tests/abc_reference.py
  Q13      the reference agrees with production on the reviewer's boundary cases (t100 set)
  Q14      dark and light class fills are achromatic: never confusable with a segment colour

  python3 tests/fix1_tests.py [--only Q01,Q05] [--json OUT]
"""
import argparse
import colorsys
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_reference as ref  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STR = render.strings()
CASES = []

SHORT = [{'category': f'S{i + 1}', 'total': v} for i, v in enumerate([50, 20, 10, 8, 5, 4, 2, 1])]
LONG_NAMES = ['Northern regional fire and rescue coordination centre', 'Southern metropolitan ambulance dispatch hub',
              'Eastern district emergency operations (overnight shift)', 'Western suburbs volunteer brigade station 14',
              'Central business district rapid response unit', 'Harbour and waterways marine rescue',
              'Airport precinct crash tender group', 'Mountain search and rescue auxiliary', 'Rural highway incident response',
              'Industrial estate hazmat team', 'University campus security liaison', 'Hospital transfer coordination desk']
LONG = [{'category': n, 'total': v} for n, v in zip(LONG_NAMES, [300, 180, 90, 60, 40, 30, 25, 20, 15, 10, 6, 4])]
TB_ROWS = [{'category': f'Station {i}', 's1': 1 + i % 3, 's2': 2, 's3': 1 + i % 2} for i in range(5)]
TITLE = {'titleSettings': {'showTitle': True, 'titleText': 'Response time ABC'}}
AXES = {'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Minutes', 'yAxisTitle': 'Station'}}
SIZES = [(300, 200), (440, 300), (720, 400)]


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


class Fail(Exception):
    pass


def check(cond, msg):
    if not cond:
        raise Fail(msg)


def merge(*parts):
    out = {}
    for p in parts:
        out = render.deep_merge(out, p)
    return out


def abc(style, **extra):
    return merge(TITLE, {'displayMode': {'mode': 'abc'}, 'abcSettings': {'style': style}}, extra)


def border(width=3):
    return {'visualBorder': {'show': True, 'width': width, 'radius': 0}}


def pad(**sides):
    return {'contentPadding': dict(sides)}


P0 = dict(top=0, right=0, bottom=0, left=0)
ASYM = dict(top=40, right=0, bottom=4, left=30)


# Every visible text box (its painted part: clipped by overflow ancestors), every stroke band
# (the visual's border rect on all four sides, the card-signature arms), every scroller.
PROBE = r"""() => {
  const host = document.getElementById('host');
  const R = e => e.getBoundingClientRect();
  const shown = e => { for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n);
    if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false; } return true; };
  const clipOf = e => { let c = { left: -1e9, top: -1e9, right: 1e9, bottom: 1e9 };
    for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
      if (n instanceof SVGElement && n.tagName.toLowerCase() !== 'svg') continue;
      const s = getComputedStyle(n);
      if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const r = R(n);
      const cl = n instanceof SVGElement ? 0 : n.clientLeft, ct = n instanceof SVGElement ? 0 : n.clientTop;
      const cw = n instanceof SVGElement ? r.width : n.clientWidth, ch = n instanceof SVGElement ? r.height : n.clientHeight;
      c = { left: Math.max(c.left, r.left + cl), top: Math.max(c.top, r.top + ct), right: Math.min(c.right, r.left + cl + cw), bottom: Math.min(c.bottom, r.top + ct + ch) };
    }
    return c; };
  const texts = [];
  const walk = n => { for (const c of n.children) { if (!shown(c)) continue; if (c.classList.contains('tb-abc-sr')) continue;
    if (Array.from(c.childNodes).some(t => t.nodeType === 3 && t.textContent.trim())) texts.push(c); walk(c); } };
  walk(host);
  const boxes = [];
  for (const e of texts) {
    let r;
    if (e instanceof SVGElement) r = R(e); else { const g = document.createRange(); g.selectNodeContents(e); r = g.getBoundingClientRect(); }
    const c = clipOf(e);
    const v = { left: Math.max(r.left, c.left), top: Math.max(r.top, c.top), right: Math.min(r.right, c.right), bottom: Math.min(r.bottom, c.bottom) };
    if (v.right - v.left < 0.5 || v.bottom - v.top < 0.5) continue;
    boxes.push({ t: e.textContent.trim().slice(0, 40), cls: (e.getAttribute('class') || e.tagName), r: v, full: { left: r.left, top: r.top, right: r.right, bottom: r.bottom } });
  }
  const strokes = [];
  for (const b of document.querySelectorAll('.codex-card-signature')) {
    if (!shown(b)) continue;
    const kids = b.querySelectorAll('*');
    if (kids.length) { kids.forEach(k => { const r = R(k); strokes.push({ who: 'signature', left: r.left, top: r.top, right: r.right, bottom: r.bottom }); }); continue; }
    const r = R(b), s = getComputedStyle(b);
    const bt = parseFloat(s.borderTopWidth), bl = parseFloat(s.borderLeftWidth), bb = parseFloat(s.borderBottomWidth), br = parseFloat(s.borderRightWidth);
    if (bt) strokes.push({ who: 'signature-top', left: r.left, right: r.right, top: r.top, bottom: r.top + bt });
    if (bl) strokes.push({ who: 'signature-left', left: r.left, right: r.left + bl, top: r.top, bottom: r.bottom });
    if (bb) strokes.push({ who: 'signature-bottom', left: r.left, right: r.right, top: r.bottom - bb, bottom: r.bottom });
    if (br) strokes.push({ who: 'signature-right', left: r.right - br, right: r.right, top: r.top, bottom: r.bottom });
    if (!bt && !bl && !bb && !br && s.backgroundColor !== 'rgba(0, 0, 0, 0)' && r.width > 0) strokes.push({ who: 'signature-bar', left: r.left, top: r.top, right: r.right, bottom: r.bottom });
  }
  const bd = document.querySelector('.time-breakdown-border');
  if (bd && shown(bd)) { const r = R(bd), sw = parseFloat(bd.getAttribute('stroke-width')) || 0, h = sw / 2;
    strokes.push({ who: 'border-left', left: r.left - h, right: r.left + h, top: r.top - h, bottom: r.bottom + h });
    strokes.push({ who: 'border-right', left: r.right - h, right: r.right + h, top: r.top - h, bottom: r.bottom + h });
    strokes.push({ who: 'border-top', left: r.left - h, right: r.right + h, top: r.top - h, bottom: r.top + h });
    strokes.push({ who: 'border-bottom', left: r.left - h, right: r.right + h, top: r.bottom - h, bottom: r.bottom + h }); }
  const ov = (a, b, t) => a.left < b.right - t && b.left < a.right - t && a.top < b.bottom - t && b.top < a.bottom - t;
  const under = [];
  for (const b of boxes) for (const s of strokes) if (ov(b.r, s, 0.25)) under.push(b.t + ' @' + s.who);
  const scrollers = [];
  for (const e of host.querySelectorAll('*')) {
    if (e instanceof SVGElement) continue;
    const s = getComputedStyle(e);
    const y = /auto|scroll/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 1;
    const x = /auto|scroll/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1;
    if (x || y) scrollers.push({ cls: e.className, sh: e.scrollHeight, ch: e.clientHeight, sw: e.scrollWidth, cw: e.clientWidth, x, y,
      bar: e.offsetWidth - e.clientWidth - (parseFloat(s.borderLeftWidth) + parseFloat(s.borderRightWidth)), rect: (r => [r.left, r.top, r.right, r.bottom])(R(e)) });
  }
  const layer = document.querySelector('.tb-abc-layer');
  const ls = layer ? getComputedStyle(layer) : null;
  const body = document.querySelector('.tb-abc');
  return { boxes, strokes, under: [...new Set(under)], scrollers,
    layerPad: ls ? [ls.paddingTop, ls.paddingRight, ls.paddingBottom, ls.paddingLeft].map(parseFloat) : null,
    layerRect: layer ? (r => [r.left, r.top, r.right, r.bottom])(R(layer)) : null,
    bodyRect: body ? (r => [r.left, r.top, r.right, r.bottom])(R(body)) : null,
    failed: TBH.instances.host.receipts.failed };
}"""


class Rig:
    def __init__(self, runner, bundle):
        self.runner, self.bundle = runner, bundle
        self.browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        self._real = None
        self.ctx = None

    @property
    def real(self):
        """A browser that paints classic scrollbars (playwright's default hides them)."""
        if self._real is None:
            self._real = self.runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                                     ignore_default_args=['--hide-scrollbars'])
        return self._real

    def mount(self, rows, objects, theme='light', vp=(440, 300), real=False, bundle=None, **extra):
        self.close()
        w, h = vp
        cfg = merge({'width': w, 'height': h, 'rows': rows, 'objects': objects, 'strings': STR}, render.THEMES[theme])
        cfg.update(extra)
        self.ctx, self.page, self.errors = render.make_page(self.real if real else self.browser, w, h, bundle or self.bundle)
        self.page.evaluate('c => TBH.mountVisual(c)', cfg)
        self.page.evaluate('TBH.settle()')
        p = self.page.evaluate(PROBE)
        check(not self.errors and not p['failed'], f'render errors {self.errors} failed {p["failed"]}')
        return p

    def ev(self, js, arg=None):
        return self.page.evaluate(js, arg) if arg is not None else self.page.evaluate(js)

    def close(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None

    def quit(self):
        self.close()
        self.browser.close()
        if self._real:
            self._real.close()


def pure(calls):
    out = subprocess.run(['node', str(HERE / 'abc_pure.cjs')], input=json.dumps(calls), capture_output=True, text=True, check=True)
    res = json.loads(out.stdout)
    return [r['value'] if r['ok'] else Fail(r['error']) for r in res]


# ─── Q01 F1 ─────────────────────────────────────────────────────────

def f1_configs():
    out = []
    for mode in ('split', 'rows', 'twin', 'tb'):
        objs = merge(abc(mode) if mode != 'tb' else merge(TITLE, AXES), border(3))
        rows = SHORT if mode != 'tb' else TB_ROWS
        for pname, p in (('p0', P0), ('asym', ASYM)):
            for vp in SIZES:
                for theme in ('light', 'hc'):
                    out.append((f'{mode}__{pname}__{theme}__{vp[0]}x{vp[1]}', rows, merge(objs, pad(**p)), theme, vp, mode, pname))
    return out


@case('Q01', 'F1: padding measured inside the border and signature strokes; default pixels unchanged')
def q01(rig):
    bad, n, touching = [], 0, 0
    for name, rows, objs, theme, vp, mode, pname in f1_configs():
        p = rig.mount(rows, objs, theme, vp)
        n += 1
        if p['under']:
            bad.append(f'{name}: under stroke {p["under"][:3]}')
        if mode != 'tb' and pname == 'p0':
            # 3 px border, 4 px corner-bracket arms on every side (mirrored): the padding is the stroke
            if p['layerPad'] != [4, 4, 4, 4]:
                bad.append(f'{name}: padding 0 applied as {p["layerPad"]}, expected the 4 px stroke extent on every side')
            else:
                touching += 1
    # default padding: the legacy surface with a border is the pre-padding head's DOM and PNG
    import padding_tests as pt
    base = pt.base_bundle()
    out = render.OUT_ROOT / 'fix1-q01'
    same = 0
    for width in (3, 8):
        for label, overlay in (('absent', {}), ('explicit', pad(top=8, right=12, bottom=0, left=12))):
            for vp in SIZES + [(360, 900)]:
                for theme in ('light', 'hc'):
                    fx = {'rows': TB_ROWS, 'objects': {}}
                    objs = merge(TITLE, AXES, border(width), overlay)
                    nm = f'q01-b{width}-{label}-{theme}-{vp[0]}x{vp[1]}'
                    a = render.render_case(rig.browser, base, nm, fx, theme, vp, objs, out / 'base', png=True, dom_out=True)
                    b = render.render_case(rig.browser, rig.bundle, nm, fx, theme, vp, objs, out / 'head', png=True, dom_out=True)
                    if a.get('domSha256') != b.get('domSha256') or a.get('pngSha256') != b.get('pngSha256'):
                        bad.append(f'{nm}: differs from the pre-padding head')
                    else:
                        same += 1
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return (f'{n} renders (4 modes x padding 0 / 40-0-4-30 x 3 sizes x light/hc, border 3): no text under a stroke; '
            f'ABC padding 0 applied as the 4 px stroke extent in {touching}/{touching}; {same} default-padding legacy renders '
            f'(border 3 and 8, absent and explicit) identical to the pre-padding head in DOM and PNG')


# ─── Q02 F2 ─────────────────────────────────────────────────────────

@case('Q02', 'F2: the ABC body never scrolls where it fits; when it cannot, it scrolls vertically inside the padded box')
def q02(rig):
    bad, n, small, rows_scroll = [], 0, [], []
    for real in (False, True):
        for style in ('split', 'rows', 'twin'):
            for fname, rows in (('short', SHORT), ('long', LONG)):
                for theme in ('light', 'hc'):
                    for vp in SIZES:
                        for pname, extra in (('default', {}), ('asym', pad(**ASYM)), ('bordered', border(3))):
                            p = rig.mount(rows, abc(style, **extra), theme, vp, real=real)
                            n += 1
                            if p['scrollers'] and style == 'rows':
                                # Rows keeps the author's Rows shown (6 by default: the ported row-limit
                                # contract, C04 / S05 / S15 / X05); its list may scroll only once the
                                # Running column is shed and every one of those item rows is drawn
                                st = rig.ev("() => ({ compact: !!document.querySelector('.tb-abc-rows-compact'), items: document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head):not(.tb-abc-row-fold)').length })")
                                if st['compact'] and st['items'] == min(6, len(rows)):
                                    rows_scroll.append(f'{style} {fname} {theme} {vp} {pname}')
                                    continue
                            if p['scrollers']:
                                s = p['scrollers'][0]
                                bad.append(f'{"real" if real else "hidden"} {style} {fname} {theme} {vp} {pname}: scrolls {s["sh"] - s["ch"]}px ({s["cls"]})')
                    # below every style's minimum: vertical scrolling only, inside the padded box
                    p = rig.mount(rows, abc(style, **border(3)), theme, (200, 150), real=real)
                    n += 1
                    for s in p['scrollers']:
                        if s['x']:
                            bad.append(f'{style} {fname} {theme} 200x150: scrolls horizontally {s["sw"] - s["cw"]}px')
                        lr = p['layerRect']
                        if s['rect'][1] < lr[1] + 4 - 0.5 or s['rect'][3] > lr[3] - 4 + 0.5:
                            bad.append(f'{style} {fname} {theme} 200x150: scroller {s["rect"]} reaches the stroke band of layer {lr}')
                    if p['under']:
                        bad.append(f'{"real" if real else "hidden"} {style} {fname} {theme} 200x150: text under a stroke {p["under"][:2]}')
                    small.append(bool(p['scrollers']))
    check(not bad, f'{len(bad)} problems: {bad[:8]}')
    return (f'{n} renders (hidden and real scrollbars): no scroll at 300x200 / 440x300 / 720x400 in Split or Twin in any name length, theme, '
            f'padding; Rows scrolls its 6 author rows (Running shed) in {len(rows_scroll)} renders: {sorted(set(r.split(" ")[3] + " " + r.split(" ")[4] for r in rows_scroll))[:6]}; '
            f'default / 40-0-4-30 / border 3; 200x150 scrolls in {sum(small)}/{len(small)}, vertically only, inside the padded box, no text under a stroke')


# ─── Q03 F3 ─────────────────────────────────────────────────────────

SIGNATURE = r"""() => {
  const root = document.querySelector('.tb-abc');
  if (!root) return null;
  const out = [];
  for (const e of root.querySelectorAll('*')) {
    if (getComputedStyle(e).display === 'none') continue;
    const own = Array.from(e.childNodes).filter(t => t.nodeType === 3).map(t => t.textContent.trim()).join(' ').trim();
    if (own) out.push(e.className + '|' + own + '|' + getComputedStyle(e).fontSize);
  }
  out.push('root:' + Array.from(root.querySelectorAll('[class]')).map(e => e.className).filter(c => /tb-abc-(rows|twin|split)\b/.test(c)).join(','));
  return out.sort();
}"""


@case('Q03', 'F3: padding yields before the content changes state; applies in full where there is room')
def q03(rig):
    bad, n, full = [], 0, 0
    for style in ('split', 'rows', 'twin'):
        for fname, rows in (('short', SHORT), ('long', LONG)):
            for vp in ((440, 300), (300, 520), (360, 260)):
                rig.mount(rows, abc(style), 'light', vp)
                want = rig.ev(SIGNATURE)
                base_scroll = rig.ev(PROBE)['scrollers']
                for value in (16, 32, 64):
                    p = rig.mount(rows, abc(style, **pad(top=value, right=value, bottom=value, left=value)), 'light', vp)
                    got = rig.ev(SIGNATURE)
                    n += 1
                    if got != want:
                        diff = sorted(set(got) ^ set(want))
                        bad.append(f'{style} {fname} {vp} pad {value}: content state changed ({len(diff)} texts differ, e.g. {diff[:2]})')
                    if p['scrollers'] and not base_scroll:
                        bad.append(f'{style} {fname} {vp} pad {value}: scrolls; the default padding does not')
        p = rig.mount(SHORT, abc(style, **pad(top=32, right=32, bottom=32, left=32)), 'light', (720, 400))
        if p['layerPad'] == [32, 32, 32, 32]:
            full += 1
        else:
            bad.append(f'{style} 720x400 pad 32: applied as {p["layerPad"]}, expected 32 on every side (room to spare)')
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return f'{n} padded renders keep the default render\'s texts, roles and font sizes and never add a scroll; padding 32 applied in full at 720x400 in {full}/3 styles'


# ─── Q04 F4 ─────────────────────────────────────────────────────────

YTITLE = r"""() => {
  const y = document.querySelector('.y-axis-title');
  if (!y) return null;
  const r = y.getBoundingClientRect();
  const labs = [...document.querySelectorAll('svg.time-breakdown text')].filter(t => /^Station \d/.test(t.textContent)).map(t => t.getBoundingClientRect());
  const hit = labs.filter(l => l.left < r.right - 0.25 && r.left < l.right - 0.25 && l.top < r.bottom - 0.25 && r.top < l.bottom - 0.25);
  return { left: r.left, right: r.right, labelsLeft: Math.min(...labs.map(l => l.left)), overlap: hit.length ? r.right - Math.min(...hit.map(l => l.left)) : 0 };
}"""


@case('Q04', 'F4: the Y-axis title never overlaps a category label or leaves the card')
def q04(rig):
    bad, n = [], 0
    rows = [{'category': f'Station {i}', 's1': 1 + i % 3, 's2': 2, 's3': 1 + i % 2} for i in range(5)]
    for fs in (12, 20, 24, 28, 32, 36):
        for left in (0, 4, 8):
            rig.mount(rows, merge({'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Minutes', 'yAxisTitle': 'Station name'},
                                   'timeBreakdownStyle': {'categoryFontSize': fs}}, pad(left=left)), 'light', (720, 400))
            r = rig.ev(YTITLE)
            n += 1
            if r is None:
                bad.append(f'fs {fs} left {left}: no Y title')
                continue
            if r['overlap'] > 0:
                bad.append(f'fs {fs} left {left}: Y title overlaps a label by {r["overlap"]:.1f}px')
            if r['left'] < -0.25:
                bad.append(f'fs {fs} left {left}: Y title leaves the card ({r["left"]:.1f})')
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return f'{n} renders (category font 12-36 x left 0/4/8): no overlap with a category label, never off the card'


# ─── Q05 F5 ─────────────────────────────────────────────────────────

PCTS = r"""() => {
  const num = s => { const m = s.match(/(<)?(\d+(?:\.\d+)?)%/); return m ? (m[1] ? null : parseFloat(m[2])) : null; };
  const bars = [...document.querySelectorAll('.tb-abc-split-block')].map(b => {
    const inside = [...b.querySelectorAll('.tb-abc-seg-label')].map(e => [e.textContent.trim()[0], num(e.textContent)]);
    const out = [...b.querySelectorAll('.tb-abc-seg-out')].map(e => [e.dataset.abcClass, num(e.textContent)]);
    const bar = b.querySelector('.tb-abc-split-bar').getBoundingClientRect();
    const segs = [...b.querySelectorAll('.tb-abc-seg')];
    const gaps = parseFloat(getComputedStyle(b.querySelector('.tb-abc-split-bar')).columnGap || '0') * (segs.length - 1);
    const basis = segs.map(e => e.getBoundingClientRect().width / (bar.width - gaps) * 100);
    const barWidth = bar.width;
    return { shares: inside.concat(out), basis, barWidth };
  });
  const legend = [...document.querySelectorAll('.tb-abc-legend-item')].map(e => [...e.querySelectorAll('.tb-abc-legend-line .tb-abc-nowrap')].map(x => num(x.textContent)));
  const twin = [...document.querySelectorAll('.tb-abc-twin-label')].map(e => num(e.textContent));
  const tips = [...document.querySelectorAll('.tb-abc-mark')].map(e => e.getAttribute('aria-label'));
  return { bars, legend, twin, tips };
}"""


def total(xs):
    return round(sum(x for x in xs if x is not None), 1)


@case('Q05', 'F5: each displayed set of class percentages totals 100.0 (largest remainder, ties to the earlier class)')
def q05(rig):
    bad = []
    values = [30, 20, 15, 12, 6, 5, 4, 3, 2, 2, 1]
    rows = [{'category': f'r{i}', 'total': v} for i, v in enumerate(values)]
    settings = {'aCut': 70, 'bCut': 95}
    p = rig.mount(rows, abc('split', abcSettings={'style': 'split', **settings}), 'light', (720, 400))
    r = rig.ev(PCTS)
    for i, b in enumerate(r['bars']):
        if total(s for _, s in b['shares']) != 100.0:
            bad.append(f'split bar {i}: {b["shares"]} totals {total(s for _, s in b["shares"])}')
    items = [l[0] for l in r['legend']] if r['legend'] and all(len(l) == 2 for l in r['legend']) else []
    vals = [l[1] for l in r['legend']] if items else []
    if items and total(items) != 100.0:
        bad.append(f'legend item shares {items} total {total(items)}')
    if vals and total(vals) != 100.0:
        bad.append(f'legend value shares {vals} total {total(vals)}')
    # exact bar geometry: each segment's painted width is its EXACT share of the bar less its 2px
    # gaps (within one device pixel), not the rounded label (the CSS text of flex-basis is serialised to 6 digits,
    # so the painted width is what is compared)
    want = ref.classify(values, aCut=70, bCut=95)
    exact = [want['classes'][c]['itemShare'] * 100 for c in 'ABC' if want['classes'][c]['count']]
    got = r['bars'][0]['basis']
    tol = 100 / r['bars'][0]['barWidth']
    if len(got) != len(exact) or any(abs(a - b) > tol for a, b in zip(got, exact)):
        bad.append(f'items bar segment widths {got} vs exact {exact} (tolerance {tol:.3f} points = 1px)')
    # twin: the of-value and of-items sets each total 100.0
    rig.mount(rows, abc('twin', abcSettings={'style': 'twin', **settings}), 'light', (720, 400))
    t = rig.ev(PCTS)['twin']
    if len(t) == 6 and (total(t[0::2]) != 100.0 or total(t[1::2]) != 100.0):
        bad.append(f'twin labels {t}: of value {total(t[0::2])}, of items {total(t[1::2])}')
    # ties: three equal thirds -> the earlier class takes the extra tenth
    thirds = [{'category': f't{i}', 'total': 1} for i in range(3)]
    rig.mount(thirds, abc('split', abcSettings={'style': 'split', 'aCut': 33, 'bCut': 66}), 'light', (720, 400))
    tb = rig.ev(PCTS)['bars'][0]['shares']
    if sorted(tb) != [['A', 33.4], ['B', 33.3], ['C', 33.3]]:
        bad.append(f'equal thirds displayed {tb}, expected A 33.4 / B 33.3 / C 33.3')
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return (f'values {values} at 70/95: item bar {r["bars"][0]["shares"]}, value bar {r["bars"][1]["shares"]} each total 100.0; '
            f'legend and twin sets total 100.0; segment widths exact within 1px; equal thirds A 33.4 / B 33.3 / C 33.3')


# ─── Q06 F6 ─────────────────────────────────────────────────────────

@case('Q06', 'F6: one item reads "1 item" in the Twin footer')
def q06(rig):
    rig.mount([{'category': 'only', 'total': 7}], abc('twin'), 'light', (720, 400))
    foot = rig.ev("() => (document.querySelector('.tb-abc-twin-foot') || {}).textContent || null")
    check(foot is not None, 'no Twin footer')
    check(not re.search(r'\b1 items\b', foot) and foot.startswith('1 item'), f'footer reads "{foot}"')
    rig.mount(SHORT, abc('twin'), 'light', (720, 400))
    many = rig.ev("() => document.querySelector('.tb-abc-twin-foot').textContent")
    check(many.startswith('8 items'), f'8 items footer reads "{many}"')
    return f'1 item: "{foot}"; 8 items: "{many}"'


# ─── Q07 F7 ─────────────────────────────────────────────────────────

@case('Q07', 'F7: finite segments that overflow in the sum are excluded with their own wording')
def q07(rig):
    seg_rows = [{'category': 'huge', 's1': 1e308, 's2': 1e308}, {'category': 'b', 's1': 3, 's2': 4}, {'category': 'c', 's1': 1, 's2': 1}]
    rig.mount(seg_rows, abc('split'), 'light', (720, 400))
    notes = rig.ev("() => [...document.querySelectorAll('.tb-abc-notice')].map(e => e.textContent)")
    marks = rig.ev("() => document.querySelectorAll('.tb-abc-mark').length")
    check(len(notes) == 1, f'notices {notes}')
    check('nonfinite' not in notes[0] and 'not a finite number' not in notes[0], f'overflow notice uses the non-finite wording: "{notes[0]}"')
    check(re.search(r'too large', notes[0]), f'overflow notice does not say the sum is too large: "{notes[0]}"')
    mixed = [{'category': 'huge', 's1': 1e308, 's2': 1e308}, {'category': 'blank', 's1': None, 's2': 1}, {'category': 'b', 's1': 3, 's2': 4}]
    rig.mount(mixed, abc('split'), 'light', (720, 400))
    both = rig.ev("() => [...document.querySelectorAll('.tb-abc-notice')].map(e => e.textContent)")
    check(len(both) == 2 and any('blank, nonnumeric or nonfinite' in x for x in both) and any('too large' in x for x in both), f'mixed notices {both}')
    return f'overflow only: "{notes[0]}" ({marks} marks); overflow + blank: {both}'


# ─── Q08 F8 ─────────────────────────────────────────────────────────

EMPTY = r"""() => { const t = document.querySelector('.time-breakdown-empty'); if (!t) return null; const r = t.getBoundingClientRect();
  return { cx: (r.left + r.right) / 2, cy: (r.top + r.bottom) / 2 }; }"""


@case('Q08', 'F8: the legacy empty state centres in the padded box, bottom side included')
def q08(rig):
    bad = []
    w, h = 440, 100
    rig.mount([], {}, 'light', (w, h))
    base = rig.ev(EMPTY)
    rig.mount([], pad(top=8, right=12, bottom=60, left=12), 'light', (w, h))
    low = rig.ev(EMPTY)
    # padded box 8..40 (height 100 - 60): the message centres at its middle, min(24, ...) as today
    want_cy = min(24, (h - 60) / 2)
    if abs(low['cy'] - want_cy) > 1.0:
        bad.append(f'bottom 60: message centre y {low["cy"]:.1f}, expected {want_cy:.1f} (no bottom: {base["cy"]:.1f})')
    rig.mount([], pad(top=8, right=0, bottom=0, left=40), 'light', (w, h))
    sh = rig.ev(EMPTY)
    want_cx = 40 + (w - 40) / 2
    if abs(sh['cx'] - want_cx) > 1.0:
        bad.append(f'left 40 right 0: message centre x {sh["cx"]:.1f}, expected {want_cx:.1f}')
    import padding_tests as pt
    pbase = pt.base_bundle()
    out = render.OUT_ROOT / 'fix1-q08'
    same = 0
    for hh in (20, 30, 48, 100, 300):
        for label, overlay in (('absent', {}), ('explicit', pad(top=8, right=12, bottom=0, left=12))):
            fx = {'rows': [], 'objects': {}}
            nm = f'q08-{label}-{hh}'
            a = render.render_case(rig.browser, pbase, nm, fx, 'light', (w, hh), overlay, out / 'base', png=True, dom_out=True)
            b = render.render_case(rig.browser, rig.bundle, nm, fx, 'light', (w, hh), overlay, out / 'head', png=True, dom_out=True)
            if a.get('domSha256') != b.get('domSha256') or a.get('pngSha256') != b.get('pngSha256'):
                bad.append(f'{nm}: differs from the pre-padding head')
            else:
                same += 1
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return f'bottom 60: centre y {low["cy"]:.1f} (want {want_cy:.1f}); left 40/right 0: centre x {sh["cx"]:.1f} (want {want_cx:.1f}); {same}/10 default renders identical to the pre-padding head'


# ─── Q09 F9 ─────────────────────────────────────────────────────────

OUTLINE = "() => [...document.querySelectorAll('.tb-abc-legend .tb-abc-chip')].map(e => e.style.boxShadow)"


@case('Q09', 'F9: a class colour override that is not #rrggbb changes neither the fill nor the outline')
def q09(rig):
    bad = []
    rig.mount(SHORT, abc('split'), 'light', (720, 400))
    want = rig.ev(OUTLINE)
    for bogus in ('red', '#abc', 'rgb(1,2,3)', '#12345g'):
        rig.mount(SHORT, abc('split', abcSettings={'style': 'split', 'aColor': {'solid': {'color': bogus}}}), 'light', (720, 400))
        got = rig.ev(OUTLINE)
        if got != want:
            bad.append(f'aColor {bogus!r}: chip outlines {got[:1]} vs default {want[:1]}')
    rig.mount(SHORT, abc('split', abcSettings={'style': 'split', 'aColor': {'solid': {'color': '#123456'}}}), 'light', (720, 400))
    valid = rig.ev(OUTLINE)
    if valid[0] == want[0]:
        bad.append('a valid #123456 override did not change the A outline')
    check(not bad, f'{len(bad)} problems: {bad[:4]}')
    return f'4 invalid overrides keep the default outline {want[0]!r}; #123456 gives {valid[0]!r}'


# ─── Q10 F10 ────────────────────────────────────────────────────────

@case('Q10', 'F10: one tab stop per class in Split Share Bars carrying every figure; every Abc_ key is used')
def q10(rig):
    bad = []
    for vp in ((720, 400), (300, 200)):
        rig.mount(SHORT, abc('split'), 'light', vp)
        stops = rig.ev("() => [...document.querySelectorAll('.tb-abc [tabindex]')].filter(e => e.tabIndex >= 0 && getComputedStyle(e).display !== 'none').map(e => e.getAttribute('aria-label'))")
        if len(stops) != 3:
            bad.append(f'{vp}: {len(stops)} tab stops, expected 3')
        for s in stops:
            if not (re.search(r'Items [\d,]+ \(\d', s or '') and re.search(r'Value .*\(\d', s or '')):
                bad.append(f'{vp}: tab stop "{s}" lacks the item or value share')
        hidden_buttons = rig.ev("() => [...document.querySelectorAll('.tb-abc [role=button]')].filter(e => e.tabIndex < 0 && !e.closest('[aria-hidden=true]')).length")
        if hidden_buttons:
            bad.append(f'{vp}: {hidden_buttons} role=button marks are not focusable and not hidden from assistive technology')
    src = '\n'.join(p.read_text() for p in (REPO / 'src').glob('*.ts'))
    unused = [k for k in STR if k.startswith('Abc_') and f'"{k}"' not in src and not any(f'`{pre}' in src and k.startswith(pre) for pre in ('Abc_Role_',))]
    if unused:
        bad.append(f'unused resource keys {unused}')
    check(not bad, f"{len(bad)} problems: {bad[:20]}")
    return '3 tab stops (one per class) at 720x400 and 300x200, each naming item and value shares; every Abc_ resource key is referenced in src'


# ─── Q11 ────────────────────────────────────────────────────────────

@case('Q11', 'mouseleave hides the tooltip; aria-pressed follows the selection')
def q11(rig):
    rig.mount(SHORT, abc('twin'), 'light', (720, 400))
    r = rig.ev("""() => { const r = TBH.instances.host.receipts; const m = document.querySelector('.tb-abc-mark'); const b = m.getBoundingClientRect();
      const h0 = r.tooltipHides;
      m.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: b.x + 3, clientY: b.y + 3 }));
      const shown = r.tooltipShows.length;
      m.dispatchEvent(new MouseEvent('mouseleave', { bubbles: false, clientX: b.x - 5, clientY: b.y - 5 }));
      return { shown, hides: r.tooltipHides - h0 }; }""")
    check(r['shown'] >= 1 and r['hides'] == 1, f'mousemove then mouseleave: {r}')
    before = rig.ev("() => [...document.querySelectorAll('.tb-abc-mark')].map(e => e.getAttribute('aria-pressed'))")
    rig.ev("() => document.querySelectorAll('.tb-abc-mark')[1].dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))")
    rig.page.wait_for_timeout(50)
    after = rig.ev("() => [...document.querySelectorAll('.tb-abc-mark')].map(e => e.getAttribute('aria-pressed'))")
    check(before == ['false'] * len(before), f'aria-pressed before selection {before}')
    check(after[1] == 'true' and after.count('true') == 1, f'aria-pressed after selecting mark 1 {after}')
    return f'tooltip shown {r["shown"]}, hidden {r["hides"]} on mouseleave; aria-pressed {before} -> {after}'


# ─── Q12 / Q13 ──────────────────────────────────────────────────────

def classes(model):
    return {str(r['index']): r['cls'] for r in model['rows']}


def prod_classify(values, a, b, rule):
    rows = [{'index': i, 'label': f'L{i}', 'value': v} for i, v in enumerate(values)]
    keys = [f'cat:{i}' for i in range(len(values))]
    out = subprocess.run(['node', str(HERE / 'abc_pure.cjs')], capture_output=True, text=True, check=True,
                         input=json.dumps([{'fn': 'classifyAbc', 'args': [rows, 0, {'aCut': a, 'bCut': b, 'rule': rule, 'rowLimit': 6}], 'keyOf': keys}]))
    return json.loads(out.stdout)[0]['value']


@case('Q12', 'decimal-boundary classifier cases: production and the reference agree with exact decimal arithmetic')
def q12(rig):
    cases = [
        ([0.8, 0.15, 0.05], 80, 95, 'before', {'0': 'A', '1': 'B', '2': 'C'}),
        ([0.8, 0.15, 0.05], 80, 95, 'after', {'0': 'A', '1': 'B', '2': 'C'}),
        ([7] * 6, 33.3, 95, 'before', {'0': 'A', '1': 'A', '2': 'B', '3': 'B', '4': 'B', '5': 'B'}),
        ([7] * 6, 33.3, 95, 'after', {'0': 'A', '1': 'B', '2': 'B', '3': 'B', '4': 'B', '5': 'C'}),
        ([50.05, 34.95, 15.0], 50, 85, 'before', {'0': 'A', '1': 'B', '2': 'C'}),
        ([0.7, 0.1, 0.15, 0.05], 80, 95, 'after', {'0': 'A', '2': 'B', '1': 'B', '3': 'C'}),
    ]
    bad = []
    for values, a, b, rule, want in cases:
        p = classes(prod_classify(values, a, b, rule))
        r = classes(ref.classify(values, keys=[f'cat:{i}' for i in range(len(values))], aCut=a, bCut=b, rule=rule))
        if p != want:
            bad.append(f'production {values} {a}/{b} {rule}: {p} expected {want}')
        if r != want:
            bad.append(f'reference {values} {a}/{b} {rule}: {r} expected {want}')
    check(not bad, f'{len(bad)} disagreements: {bad[:4]}')
    return f'{len(cases)} decimal-boundary cases: production and reference both give the exact-decimal classes'



@case('Q13', 'the reference agrees with production on boundary cases where float and decimal arithmetic disagree')
def q13(rig):
    sets = [([50.05, 34.95, 15.0], 50, 85), ([80.05, 14.95, 5.0], 50, 85), ([0.5005, 0.3495, 0.15], 50, 85),
            ([40.05, 40.05, 19.9], 50, 85), ([2] + [1] * 22, 50, 85), ([0.1, 0.2, 0.3, 0.4], 30, 60),
            ([0.1] * 10, 30, 70)]
    bad, n = [], 0
    for values, a, b in sets:
        for rule in ('before', 'after'):
            p = classes(prod_classify(values, a, b, rule))
            r = classes(ref.classify(values, keys=[f'cat:{i}' for i in range(len(values))], aCut=a, bCut=b, rule=rule))
            n += 1
            if p != r:
                bad.append(f'{values[:4]} {a}/{b} {rule}: production {p} reference {r}')
    check(not bad, f'{len(bad)} of {n} disagree: {bad[:3]}')
    return f'{n} boundary cases (the reviewer\'s t100 set and decimal-tenth sums, both rules): reference == production'


# ─── Q14 ────────────────────────────────────────────────────────────

FILLS = "() => [...document.querySelectorAll('.tb-abc-legend .tb-abc-chip')].map(e => getComputedStyle(e).backgroundColor)"


def hue_sat(css):
    m = re.match(r'rgba?\((\d+), (\d+), (\d+)', css)
    r, g, b = (int(x) / 255 for x in m.groups())
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s, l


@case('Q14', 'class fills are achromatic in light and dark: never confusable with a segment colour')
def q14(rig):
    bad, seen = [], {}
    for theme in ('light', 'dark'):
        rig.mount(SHORT, abc('split'), theme, (720, 400))
        fills = rig.ev(FILLS)
        seen[theme] = fills
        for f in fills:
            h, s, l = hue_sat(f)
            if s > 0.12:
                bad.append(f'{theme} class fill {f} saturation {s:.2f}')
        if len(set(fills)) != 3:
            bad.append(f'{theme}: class fills not distinct {fills}')
    check(not bad, f'{len(bad)} problems: {bad[:4]}')
    return f'class fills A/B/C light {seen["light"]}, dark {seen["dark"]}: saturation <= 0.12, three distinct steps'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--json', default='')
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(',') if x.strip()}
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    with sync_playwright() as runner:
        rig = Rig(runner, bundle)
        for cid, title, fn in CASES:
            if only and cid not in only:
                continue
            t0 = time.perf_counter()
            try:
                detail, ok = fn(rig), True
            except Fail as e:
                ok, detail = False, f'FAIL: {e}'
            except Exception as e:
                ok, detail = False, f'ERROR: {type(e).__name__}: {e}'
            finally:
                rig.close()
            ms = (time.perf_counter() - t0) * 1000
            results.append({'id': cid, 'title': title, 'passed': ok, 'detail': detail, 'ms': round(ms)})
            print(f"{'PASS' if ok else 'FAIL'} {cid} {title} :: {detail} ({ms:.0f} ms)", flush=True)
        rig.quit()
    passed = sum(1 for r in results if r['passed'])
    print(f'FIX1 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
