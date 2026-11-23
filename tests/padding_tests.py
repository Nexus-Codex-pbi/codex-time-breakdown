#!/usr/bin/env python3
"""Content padding (format pane card "Content padding", object `contentPadding`) named cases,
ported from pbiProgressBarCard fb3b3d8 (tests/padding_tests.py) and rewritten for Time
Breakdown's two surfaces: the legacy SVG (padding as layout arithmetic: the rows lay out in a
width narrowed by the sides' change from today's 12 px and the content group moves by
(left - 12, top - 8)) and the ABC layer (padding on the layer box).

Defaults are today's spacing per mode: Time breakdown 8/12/0/12, ABC 8/12/8/12.

  P01  T1  object absent and explicitly at the mode's defaults == the pre-padding head PAD_BASE,
           DOM and PNG, every legacy baseline case (108) and every ABC overlap/edge case (round 4: the 18
           "N more" fold cases == their re-recorded reference, tests/baselines/fold_rerecorded.json)
  P02  T2  each side x mode x N in {0, 8, 32}: that content edge moves by exactly N from N=0, the
           other three do not move (narrow and wide)
  P03  T3  no content box crosses the padded box, padding 0/8/32, at the suite sizes and 240x520;
           ABC text is never cut mid-glyph (fix round 6: ABC configs also at 120x80 and 160x100)
  P04  T4  contextmenu inside each padding strip (padding 32) and at the root reaches
           showContextMenu once with no identity; a click there does what an empty-space click
           does today; the root stays edge-to-edge (no padding/margin, scroll box fills it)
  P05  T5  starvation rule: Time breakdown never crosses the degradation-ladder rung the card sits
           on (260/200/140) and shows the default card's texts (round 4: a row left out and counted in the
           "N more" line is reported, not lost); ABC keeps min(120x60, today's content box); padding never yields
           below today's total; cards too small for any extra padding render the default DOM
  P06  T6  clamping: negative -> 0, > 64 / +Infinity -> 64, fractions round, NaN/text/null -> default
  P07  T7  composition: no pre-existing padding property (main and here); the title, the rows and
           the ABC body keep their offset from the padded box (added to, never replaced)
  P08      pane: the card shows in both modes with four 0..64 NumUpDowns named from the resource
           strings and the mode's defaults as values
  python3 tests/padding_tests.py [--only P02,P05] [--json OUT]
Exit 0 only when every selected case passes.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402
from overlap_check import fixtures as overlap_fixtures  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STR = render.strings()
PAD_BASE = os.environ.get('TB_PAD_BASE', '4493332')  # feat/abc-classification head before Content padding
MAIN_REF = 'd0280c1'
TB_DEFAULTS = {'top': 8, 'right': 12, 'bottom': 0, 'left': 12}
ABC_DEFAULTS = {'top': 8, 'right': 12, 'bottom': 8, 'left': 12}
SIDES = ('top', 'right', 'bottom', 'left')
STROKE = 4   # the default card signature's corner-bracket thickness (fix round 1, F1)


def hold_request(req, defaults):
    """F1: the starvation rule sees every moved side raised to the stroke."""
    return {k: (req[k] if req[k] == defaults[k] else max(req[k], STROKE)) for k in SIDES}


def hold_axis(va, vb, ra, rb, da, db):
    """Fix round 1 (F1) rule for one axis: a side requested off its default (da/db) is held at the
    stroke; where the starvation rule yielded the axis (va + vb < ra + rb) the held side takes its
    room from the opposite side, down to that side's own floor."""
    fa, fb = (STROKE if ra != da else 0), (STROKE if rb != db else 0)
    yielded = va + vb < (max(ra, fa) if ra != da else ra) + (max(rb, fb) if rb != db else rb)
    if va < fa:
        need, va = fa - va, fa
        if yielded:
            vb = max(fb, vb - need)
    if vb < fb:
        need, vb = fb - vb, fb
        if yielded:
            va = max(fa, va - need)
    return va, vb
MIN_W, MIN_H = 120, 60
LADDER = (260, 200, 140)
CASES = []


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


def pad(**sides):
    return {'contentPadding': dict(sides)}


NEG_STATE = {'rows': [{'category': 'a', 'total': 5}, {'category': 'b', 'total': -2}]}


# name -> (fixture, objects, fixed height or None, surface)
def modes():
    fx = render.load_fixtures()
    rows = pareto_rows()
    title = {'titleSettings': {'showTitle': True, 'titleText': 'Hours by team'}}
    return {
        'tb-many': (fx['many-rows'], render.deep_merge(fx['many-rows'].get('objects', {}), title), None, 'tb'),
        'tb-three': (fx['three-seg'], {}, None, 'tb'),
        'abc-split': ({'rows': rows}, abc_objects('split'), 120, 'abc'),
        'abc-rows': ({'rows': rows}, abc_objects('rows', abcSettings={'rowLimit': 40}), None, 'abc'),
        'abc-twin': ({'rows': rows}, abc_objects('twin'), 120, 'abc'),
        'abc-state': (NEG_STATE, abc_objects('split'), None, 'abc'),
    }


# Legacy surface: the content group (svg > g) against the svg; `bottom` is measurable when the
# svg is taller than the card (the rows scroll), since the svg is sized to the content then.
GEOM_TB = """() => {
  const root = document.getElementById('host');
  const sc = document.querySelector('.time-breakdown-scroll');
  const s = document.querySelector('svg.time-breakdown');
  const g = s.querySelector(':scope > g');
  const sr = s.getBoundingClientRect(), r = g.getBoundingClientRect();
  const t = s.querySelector('.time-breakdown-title');
  const tr = t.getBoundingClientRect();
  const rs = getComputedStyle(root), rr = root.getBoundingClientRect(), cr = sc.getBoundingClientRect();
  const m = (g.getAttribute('transform') || '').match(/translate\\(([-\\d.]+),([-\\d.]+)\\)/);
  return {
    gap: { left: r.left - sr.left, top: r.top - sr.top, right: sr.right - r.right, bottom: sr.bottom - r.bottom },
    svg: [sr.width, sr.height], overflow: sc.scrollHeight > sc.clientHeight,
    translate: m ? [+m[1], +m[2]] : null, transform: g.getAttribute('transform'), titleTransform: t.getAttribute('transform'),
    title: getComputedStyle(t).display !== 'none' && t.textContent ? { left: tr.left - sr.left, top: tr.top - sr.top } : null,
    texts: Array.from(s.querySelectorAll('text')).filter(e => !e.closest('.tick') && getComputedStyle(e).display !== 'none' && e.textContent.trim()).length,
    // round 4 (P05 restated): the same texts split into each row's (by data-key), the rest, and the rows the "N more" line counts
    ...(() => {
      const shown = Array.from(s.querySelectorAll('text')).filter(e => !e.closest('.tick') && getComputedStyle(e).display !== 'none' && e.textContent.trim());
      const rowTexts = {}; let other = 0, more = 0;
      for (const e of shown) {
        const row = e.closest('g[data-key]');
        if (row) rowTexts[row.getAttribute('data-key')] = (rowTexts[row.getAttribute('data-key')] || 0) + 1;
        else if (e.classList.contains('tb-rows-more')) more = parseInt((e.textContent.match(/\d+/) || ['0'])[0], 10);
        else other++;
      }
      return { rowTexts, other, more };
    })(),
    root: { padding: [rs.paddingTop, rs.paddingRight, rs.paddingBottom, rs.paddingLeft].join(' '), margin: [rs.marginTop, rs.marginRight, rs.marginBottom, rs.marginLeft].join(' '),
            rect: [rr.left, rr.top, rr.width, rr.height], containerRect: [cr.left, cr.top, cr.width, cr.height] },
  };
}"""

# ABC surface: the layer's children against the layer's inner box (scroll to the end for bottom).
GEOM_ABC = """() => {
  const root = document.getElementById('host');
  const sc = document.querySelector('.time-breakdown-scroll');
  const c = document.querySelector('.tb-abc-layer');
  const cs = getComputedStyle(c);
  const px = v => parseFloat(v);
  const measure = () => {
    const r = c.getBoundingClientRect();
    const inner = { left: r.left + c.clientLeft, top: r.top + c.clientTop, right: r.left + c.clientLeft + c.clientWidth, bottom: r.top + c.clientTop + c.clientHeight };
    let u = null;
    for (const k of c.children) {
      if (getComputedStyle(k).position === 'absolute') continue;
      const b = k.getBoundingClientRect();
      if (b.width === 0 && b.height === 0) continue;
      u = u ? { left: Math.min(u.left, b.left), top: Math.min(u.top, b.top), right: Math.max(u.right, b.right), bottom: Math.max(u.bottom, b.bottom) }
            : { left: b.left, top: b.top, right: b.right, bottom: b.bottom };
    }
    return { inner, u };
  };
  c.scrollTop = 0; const a = measure();
  c.scrollTop = c.scrollHeight; const b = measure();
  c.scrollTop = 0;
  const rs = getComputedStyle(root), rr = root.getBoundingClientRect(), cr = sc.getBoundingClientRect();
  return {
    border: { w: c.clientWidth, h: c.clientHeight },
    pad: { top: px(cs.paddingTop), right: px(cs.paddingRight), bottom: px(cs.paddingBottom), left: px(cs.paddingLeft) },
    inline: c.style.padding,
    overflow: c.scrollHeight > c.clientHeight,
    fill: !!c.querySelector(':scope > .tb-abc-state'),
    gap: a.u && b.u ? { top: a.u.top - a.inner.top, left: a.u.left - a.inner.left, right: a.inner.right - a.u.right, bottom: b.inner.bottom - b.u.bottom } : null,
    root: { padding: [rs.paddingTop, rs.paddingRight, rs.paddingBottom, rs.paddingLeft].join(' '), margin: [rs.marginTop, rs.marginRight, rs.marginBottom, rs.marginLeft].join(' '),
            rect: [rr.left, rr.top, rr.width, rr.height], containerRect: [cr.left, cr.top, cr.width, cr.height] },
  };
}"""


class Rig:
    def __init__(self, browser, bundle):
        self.browser, self.bundle = browser, bundle
        self.ctx = None

    def mount(self, rows, objects, theme='light', vp='narrow', before=None, bundle=None, **extra):
        self.close()
        width, height = render.VIEWPORTS[vp] if isinstance(vp, str) else vp
        config = render.deep_merge({'width': width, 'height': height, 'rows': rows, 'objects': objects, 'strings': STR}, render.THEMES[theme])
        config.update(extra)
        self.ctx, self.page, self.errors = render.make_page(self.browser, width, height, bundle or self.bundle)
        if before:  # JS run on the config before mounting (values JSON cannot carry: NaN, Infinity)
            self.page.evaluate(f'c => {{ {before}; window.__cfg = c; }}', config)
            self.page.evaluate('TBH.mountVisual(window.__cfg)')
        else:
            self.page.evaluate('c => TBH.mountVisual(c)', config)
        self.page.evaluate('TBH.settle()')
        failed = self.page.evaluate('TBH.instances.host.receipts.failed')
        check(not self.errors and not failed, f'render errors {self.errors} failed {failed}')

    def geom(self, surface):
        return self.page.evaluate(GEOM_TB if surface == 'tb' else GEOM_ABC)

    def close(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None


def fixture_extra(fixture):
    return {k: fixture[k] for k in ('segment', 'formats', 'names', 'noDataView') if k in fixture}


def mode_mount(rig, name, objects_extra, vp, theme='light'):
    fixture, objects, height, surface = modes()[name]
    if height and isinstance(vp, str):
        vp = (render.VIEWPORTS[vp][0], height)
    rig.mount(fixture['rows'], render.deep_merge(objects, objects_extra), theme, vp, **fixture_extra(fixture))
    return surface


# ─── P01 (T1) ───────────────────────────────────────────────────────

def base_bundle():
    """The pre-padding head built with this harness (cached by sha)."""
    out = render.OUT_ROOT / 'pad-base-out'
    src = render.OUT_ROOT / 'pad-base-src'
    sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', PAD_BASE], capture_output=True, text=True, check=True).stdout.strip()
    bundle, stamp = out / 'bundle' / 'visual.js', out / 'source-sha.txt'
    if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
        return bundle
    shutil.rmtree(src, ignore_errors=True)
    src.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
    os.symlink(REPO / 'node_modules', src / 'node_modules')
    subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=dict(os.environ, TB_OUT=str(out)), check=True, capture_output=True)
    stamp.write_text(sha + '\n')
    return bundle


def t1_jobs():
    """(name, fixture, theme, vp, objects, mode-defaults)"""
    fx = render.load_fixtures()
    jobs = [(name, fx[f], theme, vp, fx[f].get('objects', {}), TB_DEFAULTS) for name, f, theme, vp in render.case_matrix(render.baseline_fixtures())]
    for style in ('split', 'rows', 'twin'):
        for fname, (fixture, extra) in overlap_fixtures().items():
            for theme in ('light', 'dark', 'hc'):
                for vp in ('narrow', 'wide'):
                    jobs.append((f'abc-{style}__{fname}__{theme}__{vp}', fixture, theme, vp, render.deep_merge(abc_objects(style), extra), ABC_DEFAULTS))
    import abc_render
    for name, (fixture, objects) in abc_render.edge_cases().items():
        for theme in ('light', 'dark'):
            jobs.append((f'edge-{name}__{theme}__narrow', fixture, theme, 'narrow', objects, ABC_DEFAULTS))
    rows = pareto_rows()
    for style in ('split', 'rows', 'twin'):
        jobs.append((f'w240-{style}__light__240x520', {'rows': rows}, 'light', (240, 520), abc_objects(style), ABC_DEFAULTS))
    return jobs


def render_set(rig, bundle, jobs, explicit, out):
    res = {}
    for name, fixture, theme, vp, objects, defaults in jobs:
        fx = dict(fixture, objects={})
        overlay = render.deep_merge(objects, pad(**defaults)) if explicit else objects
        res[name] = render.render_case(rig.browser, bundle, name, fx, theme, vp, overlay, out, png=True, dom_out=True)
    return res


@case('P01', 'T1: absent and explicit mode default == pre-padding head, DOM + PNG, all legacy and ABC cases')
def p01(rig):
    base = base_bundle()
    jobs = t1_jobs()
    root = render.OUT_ROOT / 'pad-t1'
    shutil.rmtree(root, ignore_errors=True)
    a = render_set(rig, base, jobs, False, root / 'base')
    b = render_set(rig, rig.bundle, jobs, False, root / 'absent')
    c = render_set(rig, rig.bundle, jobs, True, root / 'explicit-default')
    bad = []
    # fix round 1: the ABC mode itself changed after the padding head (palette, F5 percentages,
    # F10 tab stops, F2 shedding), so ABC cases compare absent vs explicit default AT HEAD; the
    # legacy cases still compare against the pre-padding head (saved reports' pixels).
    legacy_names = {j[0] for j in jobs if j[5] is TB_DEFAULTS}
    # fix round 8: a legacy case may differ from the pre-padding head only by the owner-approved named classes
    # (copy_classes.legacy_classes); such a case must still be identical between absent and explicit default at head
    from copy_classes import legacy_classes
    named = {}
    # round 4 (coordinator ruling): a legacy case the 9ad7f2c row fold moved on purpose (its render carries the
    # "N more" line) compares with its re-recorded reference (tests/baselines/fold_rerecorded.json `control`: the
    # baseline dom/png files re-recorded at 9ad7f2c) instead of the pre-padding head, absent and explicit default both
    import hashlib
    fold = json.loads((HERE / 'baselines' / 'fold_rerecorded.json').read_text())['control']
    refs = {n: {'domSha256': hashlib.sha256((HERE / 'baselines' / 'dom' / f'{n}.txt').read_bytes()).hexdigest(),
                'pngSha256': hashlib.sha256((HERE / 'baselines' / 'png' / f'{n}.png').read_bytes()).hexdigest()} for n in fold}
    for name in a:
        if name in legacy_names and name in refs:
            continue
        if name in legacy_names and a[name].get('domSha256') != b[name].get('domSha256'):
            cls = legacy_classes(name, (root / 'base' / 'dom' / f'{name}.txt').read_text(),
                                 (root / 'absent' / 'dom' / f'{name}.txt').read_text())
            if cls:
                named[name] = '+'.join(cls)
        if name in legacy_names and name in refs:
            pairs = (('absent (re-recorded fold)', refs[name], b[name]), ('explicit (re-recorded fold)', refs[name], c[name]))
        elif name in named:
            pairs = (('absent=explicit (head, named)', b[name], c[name]),)
        elif name in legacy_names:
            pairs = (('absent', a[name], b[name]), ('explicit', a[name], c[name]))
        else:
            pairs = (('absent=explicit (head)', b[name], c[name]),)
        for label, ra, rb in pairs:
            for r in (ra, rb):
                if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
                    bad.append(f'{label} {name} finding {r.get("exception") or r.get("pageErrors") or r.get("failedDetail")}')
            if ra.get('domSha256') != rb.get('domSha256'):
                bad.append(f'{label} {name} DOM')
            if ra.get('pngSha256') != rb.get('pngSha256'):
                bad.append(f'{label} {name} PNG')
    check(not bad, f'{len(bad)} differences: {bad[:6]}')
    legacy = len(legacy_names)
    return (f'{len(jobs)} cases: {legacy} legacy x (absent, explicit default) identical to {PAD_BASE} in DOM and PNG bytes '
            f'except {len(named)} named-class cases {sorted(set(named.values()))} (absent == explicit default at head) and '
            f'{sum(1 for n in legacy_names if n in refs)} "N more" fold cases identical to their re-recorded reference; '
            f'{len(jobs) - legacy} ABC: absent identical to explicit default at head (ABC changed in fix round 1)')


# ─── P02 (T2) ───────────────────────────────────────────────────────

@case('P02', 'T2: each side x mode x N in {0,8,32} moves that content edge by exactly N, others still')
def p02(rig):
    bad, checks, skipped, f3_yields = [], 0, [], []
    for name in modes():
        for vp in ('narrow', 'wide'):
            zero = {s: 0 for s in SIDES}
            surface = mode_mount(rig, name, pad(**zero), vp)
            g0 = rig.geom(surface)
            check(g0['gap'] is not None, f'{name} {vp}: no content rendered')
            # the bottom edge is measurable where the content defines it: a scrolling card
            # (svg/layer sized to the content) or a filling ABC panel
            bottom_ok = g0['overflow'] or g0.get('fill')
            if not bottom_ok:
                skipped.append(f'{name} {vp}')
            # fix round 1 (F1): a side moved off its mode default is held at the stroke extent
            # (the default corner bracket: 4 px on every side, mirrored), so 0 applies as 4 and the
            # edge moves by applied(N) - applied(0); a side AT its default is never held
            defaults = TB_DEFAULTS if surface == 'tb' else ABC_DEFAULTS
            applied = lambda s, v: v if v == defaults[s] else max(v, STROKE)
            natural = None
            if surface == 'tb':
                mode_mount(rig, name, pad(**dict(zero, top=8)), vp)
                natural = (rig.geom(surface)['title'] or {}).get('top')
            for side in SIDES:
                for n in (0, 8, 32):
                    mode_mount(rig, name, pad(**dict(zero, **{side: n})), vp)
                    g = rig.geom(surface)
                    for s in SIDES:
                        if s == 'bottom' and not bottom_ok:
                            continue
                        want = g0['gap'][s] + ((applied(s, n) - applied(s, 0)) if s == side else 0)
                        tol = 1.0 if (s == 'bottom' and surface == 'abc' and g['overflow'] and not g.get('fill')) else 0.01
                        checks += 1
                        if surface == 'abc' and s == side and g0['gap'][s] - tol <= g['gap'][s] < want - tol:
                            # F3: the moved side yielded before the content changed state (recorded)
                            f3_yields.append(f'{name} {vp} {side}={n}: {g["gap"][s] - g0["gap"][s]:.0f} of {want - g0["gap"][s]:.0f}')
                            continue
                        if abs(g['gap'][s] - want) > tol:
                            bad.append(f'{name} {vp} {side}={n}: {s} gap {g["gap"][s]:.2f}, want {want:.2f}')
                    if surface == 'tb' and g0['title'] and g['title']:
                        # the title moves with left and with top (top clamp: baseline never above
                        # its font size, so below 4 px the title stops at top - 4)
                        tl = g0['title']['left'] + ((applied('left', n) - applied('left', 0)) if side == 'left' else 0)
                        req_top = n if side == 'top' else 0
                        tt = natural + max(applied('top', req_top) - 8, -4)
                        if req_top != defaults['top']:
                            tt = max(tt, STROKE)   # a moved top never puts the title under the top stroke
                        checks += 1
                        if abs(g['title']['left'] - tl) > 0.01 or abs(g['title']['top'] - tt) > 0.01:
                            bad.append(f'{name} {vp} {side}={n}: title at {g["title"]}, want left {tl} top {tt}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{checks} edge checks exact (6 modes x 2 sizes x 4 sides x 3 values; zero sides held at the 4 px stroke, F1); '
            f'bottom not content-defined (card taller than its content) in {skipped}; ABC side yielded (F3) in {f3_yields}')


# ─── P03 (T3) ───────────────────────────────────────────────────────

CONTAIN_TB = """([p, allow]) => {
  // allow (from the default render): per class, how far that element already sits outside
  // today's box (`box`) and outside the card (`edge`); the rotated Y title lives in today's
  // 12px left inset. Unclassed elements get no allowance. Returns this render's figures too.
  const s = document.querySelector('svg.time-breakdown');
  const sr = s.getBoundingClientRect();
  const box = { left: sr.left + p.left, right: sr.right - p.right, top: sr.top + Math.max(0, p.top - 8), bottom: sr.bottom - p.bottom };
  const problems = [], seen = {};
  let boxes = 0;
  for (const e of s.querySelectorAll(':scope > g *, :scope > .time-breakdown-title')) {
    if (e.closest('.codex-card-signature') || getComputedStyle(e).display === 'none') continue;
    const b = e.getBoundingClientRect();
    if (b.width === 0 && b.height === 0) continue;
    boxes++;
    const cls = e.getAttribute('class') || '';
    const outBox = Math.max(0, box.left - b.left, b.right - box.right, box.top - b.top, b.bottom - box.bottom);
    const outEdge = Math.max(0, sr.left - b.left, b.right - sr.right);
    if (cls) seen[cls] = { box: Math.max(seen[cls]?.box || 0, outBox), edge: Math.max(seen[cls]?.edge || 0, outEdge) };
    const a = (cls && allow && allow[cls]) || { box: 0, edge: 0 };
    const label = e.tagName + (cls ? '.' + cls : '') + ' "' + (e.textContent || '').slice(0, 20) + '"';
    if (outBox > a.box + 0.5) problems.push('box ' + label + ' [' + b.left.toFixed(1) + ',' + b.top.toFixed(1) + ',' + b.right.toFixed(1) + ',' + b.bottom.toFixed(1) + '] vs [' + box.left.toFixed(1) + ',' + box.top.toFixed(1) + ',' + box.right.toFixed(1) + ',' + box.bottom.toFixed(1) + '] allowed ' + a.box.toFixed(1));
    if (outEdge > a.edge + 0.5) problems.push('edge ' + label + ' ' + outEdge.toFixed(1) + ' px off the card, default ' + a.edge.toFixed(1));
  }
  const sc = document.querySelector('.time-breakdown-scroll');
  return { problems, boxes, seen, overflow: sc.scrollHeight > sc.clientHeight };
}"""

CONTAIN_ABC = """() => {
  const c = document.querySelector('.tb-abc-layer');
  const cs = getComputedStyle(c);
  const px = v => parseFloat(v);
  c.scrollTop = 0;
  const r = c.getBoundingClientRect();
  const box = { left: r.left + c.clientLeft + px(cs.paddingLeft), right: r.left + c.clientLeft + c.clientWidth - px(cs.paddingRight),
                top: r.top + c.clientTop + px(cs.paddingTop), bottom: r.top + c.clientTop + Math.max(c.clientHeight, c.scrollHeight) - px(cs.paddingBottom) };
  const problems = [];
  let boxes = 0;
  // fix round 1 (F2): the ABC body is the scroller; it must sit inside the padded box and whatever it
  // scrolls must sit inside its own scrolled extent (top .. top + scrollHeight)
  const body = c.querySelector('.tb-abc');
  const bodyScrolls = !!body && body.scrollHeight > body.clientHeight + 1;
  if (body) body.scrollTop = 0;
  let inner = null;
  if (bodyScrolls) {
    const br = body.getBoundingClientRect();
    inner = { top: br.top + body.clientTop, bottom: br.top + body.clientTop + body.scrollHeight };
  }
  for (const e of c.querySelectorAll('*')) {
    if (e.closest('.tb-abc-sr')) continue;
    const b = e.getBoundingClientRect();
    if (b.width === 0 && b.height === 0) continue;
    boxes++;
    const label = (e.className && typeof e.className === 'string' ? e.className : e.tagName) + ' "' + (e.textContent || '').slice(0, 20) + '"';
    const yb = inner && e !== body && body.contains(e) ? inner : box;
    if (b.left < box.left - 0.5 || b.right > box.right + 0.5) problems.push('x ' + label + ' [' + b.left.toFixed(1) + ',' + b.right.toFixed(1) + '] vs [' + box.left.toFixed(1) + ',' + box.right.toFixed(1) + ']');
    if (b.top < yb.top - 0.5 || b.bottom > yb.bottom + 0.5) problems.push('y ' + label + ' [' + b.top.toFixed(1) + ',' + b.bottom.toFixed(1) + '] vs [' + yb.top.toFixed(1) + ',' + yb.bottom.toFixed(1) + ']');
    const hasText = Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    if (!hasText) continue;
    const st = getComputedStyle(e);
    const hidden = st.overflow === 'hidden' || st.overflowX === 'hidden';
    if (hidden && e.scrollWidth > e.clientWidth + 1 && st.textOverflow !== 'ellipsis') problems.push('cut ' + label);
  }
  return { problems, boxes, overflow: c.scrollHeight > c.clientHeight || bodyScrolls };
}"""


# ABC layout fingerprint relative to the layer's content box: the applied padding, then every body
# element's class, size and offset from the body, and whether the body scrolls. Two renders whose
# layer content boxes are the same size must give the same fingerprint (the renderer is handed the
# content box, nothing else).
ABC_LAYOUT = """() => {
  const l = document.querySelector('.tb-abc-layer'), b = document.querySelector('.tb-abc');
  const cs = getComputedStyle(l), px = v => Math.round(parseFloat(v));
  const applied = [px(cs.paddingTop), px(cs.paddingRight), px(cs.paddingBottom), px(cs.paddingLeft)];
  if (!b) return { applied, layout: [] };
  b.scrollTop = 0;
  const br = b.getBoundingClientRect();
  const layout = [b.scrollHeight > b.clientHeight + 1, Math.round(br.width), Math.round(br.height)];
  for (const e of b.querySelectorAll('*')) {
    // not rendered (display: none, e.g. the Rows tracks at levels 4-5): its 0x0 rect at the viewport origin would read
    // as the applied padding, not as layout (fix round 6)
    if (!e.getClientRects().length) continue;
    const r = e.getBoundingClientRect();
    layout.push([typeof e.className === 'string' ? e.className : e.tagName,
                 Math.round(r.left - br.left), Math.round(r.top - br.top), Math.round(r.width), Math.round(r.height)]);
  }
  return { applied, layout };
}"""


@case('P03', 'T3: no content box crosses the padded box (ABC: no text cut), padding 0/8/32 at every suite size')
def p03(rig):
    fx = render.load_fixtures()
    rows = pareto_rows()
    long = overlap_fixtures()['long-names-font16']
    configs = {
        'three-seg': (fx['three-seg'], {}, 'tb'),
        'many-rows': (fx['many-rows'], {}, 'tb'),
        'long-names': (fx['long-names'], {}, 'tb'),
        'total-bound': (fx['total-bound'], {}, 'tb'),
        'styled-a': (fx['styled-a'], {}, 'tb'),
        'title': (fx['three-seg'], {'titleSettings': {'showTitle': True, 'titleText': 'Hours by team this quarter'}}, 'tb'),
        'abc-split': ({'rows': rows}, abc_objects('split'), 'abc'),
        'abc-rows': ({'rows': rows}, abc_objects('rows'), 'abc'),
        'abc-twin': ({'rows': rows}, abc_objects('twin'), 'abc'),
        'abc-split-long': (long[0], render.deep_merge(abc_objects('split'), long[1]), 'abc'),
        'abc-rows-long': (long[0], render.deep_merge(abc_objects('rows'), long[1]), 'abc'),
        'abc-twin-long': (long[0], render.deep_merge(abc_objects('twin'), long[1]), 'abc'),
        'abc-state': (NEG_STATE, abc_objects('split'), 'abc'),
    }
    sizes = {'narrow': 'narrow', 'wide': 'wide', '240x520': (240, 520)}
    # fix round 6 (review 6 F2): the two small tiles where Rows cut its Share figures sideways, ABC configs only
    abc_only = {'120x80': (120, 80), '160x100': (160, 100)}
    sizes.update(abc_only)
    base = base_bundle()
    bad, n, boxes, head_scrolls, allowances, equivalent = [], 0, 0, [], set(), 0
    for cname, (fixture, objects, surface) in configs.items():
        for sname, vp in sizes.items():
            if surface == 'tb' and sname in abc_only:
                continue
            base_objects = render.deep_merge(fixture.get('objects', {}), objects)
            w, h = render.VIEWPORTS[vp] if isinstance(vp, str) else vp
            allow = None
            if surface == 'tb':
                rig.mount(fixture['rows'], base_objects, 'light', vp, **fixture_extra(fixture))
                allow = rig.page.evaluate(CONTAIN_TB, [TB_DEFAULTS, None])['seen']
                allowances.update({f'{k}:{v["box"]:.1f}/{v["edge"]:.1f}' for k, v in allow.items() if v['box'] > 0 or v['edge'] > 0})
            for value in (0, 8, 32):
                p = {s: value for s in SIDES}
                rig.mount(fixture['rows'], render.deep_merge(base_objects, pad(**p)), 'light', vp, **fixture_extra(fixture))
                if surface == 'tb':
                    # the legacy box: the sides as applied (the starvation rule may yield them),
                    # read back from the content group's translate and the svg
                    g = rig.geom('tb')
                    applied = dict(p)
                    if g['translate']:
                        applied['left'] = g['translate'][0] + 12
                    r = rig.page.evaluate(CONTAIN_TB, [applied, allow])
                else:
                    r = rig.page.evaluate(CONTAIN_ABC)
                    # ABC sizes its body to the content box it is handed: with padding v it may
                    # scroll only where the pre-padding head scrolls the same content box
                    # ...and lays out exactly as a default card with the same content box (the box handed to
                    # the renderer is the padded one: width and height both follow the applied sides)
                    here = rig.page.evaluate(ABC_LAYOUT)
                    t, rr, bb, ll = here['applied']
                    rig.mount(fixture['rows'], base_objects, 'light', (w - ll - rr + 24, h - t - bb + 16), **fixture_extra(fixture))
                    same = rig.page.evaluate(ABC_LAYOUT)
                    equivalent += 1
                    if same['layout'] != here['layout']:
                        diff = next((f'{x} vs {y}' for x, y in zip(here['layout'], same['layout']) if x != y), f'{len(here["layout"])} vs {len(same["layout"])} elements')
                        bad.append(f'{cname} {sname} pad {value} (applied {here["applied"]}): lays out unlike a default card of the same content box: {diff}')
                    if r['overflow']:
                        rig.mount(fixture['rows'], base_objects, 'light', (w - 2 * value + 24, h - 2 * value + 16), bundle=base, **fixture_extra(fixture))
                        if not rig.page.evaluate(CONTAIN_ABC)['overflow']:
                            bad.append(f'{cname} {sname} pad {value}: content overflows the padded box; {PAD_BASE} fits the same content box')
                        else:
                            head_scrolls.append(f'{cname} {sname} pad {value}')
                n += 1
                boxes += r['boxes']
                if r['boxes'] == 0:
                    bad.append(f'{cname} {sname} {value}: nothing rendered')
                for prob in r['problems'][:2]:
                    bad.append(f'{cname} {sname} pad {value}: {prob}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{n} renders ({len(configs)} configs x 3 sizes x 3 paddings, ABC configs also at 120x80 and 160x100), {boxes} boxes inside the padded box, no ABC text cut; '
            f'ABC scrolls only where {PAD_BASE} scrolls the same content box ({len(head_scrolls)}: {head_scrolls}); '
            f'{equivalent} ABC renders lay out identically to a default card with the same content box; '
            f'legacy elements outside today\'s box in the default render (class:box/edge px, allowed no further): {sorted(allowances)}')


# ─── P04 (T4) ───────────────────────────────────────────────────────

STRIPS = """(p) => {
  const root = document.getElementById('host');
  const sc = document.querySelector('.time-breakdown-scroll');
  const layer = document.querySelector('.tb-abc-layer');
  const box = (layer || sc).getBoundingClientRect();
  const L = box.left, T = box.top, R = box.right, B = box.bottom;
  const midX = (L + R) / 2, midY = (T + B) / 2;
  const pts = { top: [midX, T + p.top / 2], bottom: [midX, B - p.bottom / 2], left: [L + p.left / 2, midY], right: [R - p.right / 2, midY] };
  const rec = TBH.instances.host.receipts;
  const out = {};
  for (const [side, [x, y]] of Object.entries(pts)) {
    // a scrolling card shows its bottom padding at the end of the scroll range
    const scroller = layer || sc;
    scroller.scrollTop = side === 'bottom' ? scroller.scrollHeight : 0;
    const hit = document.elementFromPoint(x, y);
    // fix round 4: no element at the strip point (it lies outside the page) is a finding, not a checker crash
    if (!hit) { out[side] = { hitInVisual: false, hitClass: `nothing at (${x}, ${y})`, surface: false, menu: [], prevented: false,
                              clickEffects: { select: 0, clear: 0, tooltip: 0, menus: 0 } }; continue; }
    const m0 = rec.contextMenus.length, s0 = rec.selectCalls.length, c0 = rec.clearCalls, t0 = rec.tooltipShows.length;
    const ev = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: x, clientY: y });
    hit.dispatchEvent(ev);
    const menu = rec.contextMenus.slice(m0);
    hit.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
    out[side] = { hitInVisual: root.contains(hit), hitClass: (hit.getAttribute && hit.getAttribute('class')) || hit.tagName,
                  surface: layer ? hit === layer : (hit.classList.contains('time-breakdown-bg') || hit === s(hit)), menu, prevented: ev.defaultPrevented,
                  clickEffects: { select: rec.selectCalls.length - s0, clear: rec.clearCalls - c0, tooltip: rec.tooltipShows.length - t0, menus: rec.contextMenus.length - m0 - menu.length } };
  }
  function s(h) { return document.querySelector('svg.time-breakdown'); }
  const m0 = rec.contextMenus.length;
  root.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 1, clientY: 1 }));
  out.root = { menu: rec.contextMenus.slice(m0) };
  return out;
}"""

EMPTY_CLICK = """() => {
  // today's empty-space click: the background under the last row of a default render
  const sc = document.querySelector('.time-breakdown-scroll');
  const rec = TBH.instances.host.receipts;
  const r = sc.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.bottom - 3;
  const hit = document.elementFromPoint(x, y);
  const s0 = rec.selectCalls.length, c0 = rec.clearCalls, t0 = rec.tooltipShows.length, m0 = rec.contextMenus.length;
  hit.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
  return { hit: hit.getAttribute('class') || hit.tagName, effects: { select: rec.selectCalls.length - s0, clear: rec.clearCalls - c0, tooltip: rec.tooltipShows.length - t0, menus: rec.contextMenus.length - m0 } };
}"""


@case('P04', 'T4: contextmenu in each padding strip (32) and at the root reaches showContextMenu; root edge-to-edge')
def p04(rig):
    fx = render.load_fixtures()
    rig.mount(fx['three-seg']['rows'], {}, 'light', 'wide')
    today = rig.page.evaluate(EMPTY_CLICK)
    check(today['hit'] == 'time-breakdown-bg', f'empty-space reference click hit {today["hit"]}')
    bad, n, yielded = [], 0, []
    p = {s: 32 for s in SIDES}
    for name in modes():
        for vp in ('narrow', 'wide'):
            surface = mode_mount(rig, name, pad(**p), render.VIEWPORTS[vp])  # suite sizes, no yield
            g = rig.geom(surface)
            if g['root']['padding'] != '0px 0px 0px 0px' or g['root']['margin'] != '0px 0px 0px 0px':
                bad.append(f'{name} {vp}: root padding {g["root"]["padding"]} margin {g["root"]["margin"]}')
            if [round(v, 2) for v in g['root']['rect']] != [round(v, 2) for v in g['root']['containerRect']]:
                bad.append(f'{name} {vp}: scroll box {g["root"]["containerRect"]} does not fill the root {g["root"]["rect"]}')
            strips = p
            if surface == 'abc' and g['pad'] != p:
                # fix round 1 (F3): padding yields before the content changes state (here a Rows
                # list that already scrolls at the default padding would scroll further); the strips
                # are then the applied sides, which must still exceed the defaults
                if all(ABC_DEFAULTS[k] < g['pad'][k] < 32 for k in SIDES):
                    yielded.append(f'{name} {vp} {g["pad"]}')
                    strips = g['pad']
                else:
                    bad.append(f'{name} {vp}: layer padding {g["pad"]}, want 32 each side (or a yield above the defaults)')
            if surface == 'tb' and g['translate'] != [20, 24]:
                bad.append(f'{name} {vp}: content translate {g["translate"]}, want [20, 24]')
            r = rig.page.evaluate(STRIPS, strips)
            for side in SIDES + ('root',):
                n += 1
                s = r[side]
                if len(s['menu']) != 1 or not s['menu'][0]['empty']:
                    bad.append(f'{name} {vp} {side}: showContextMenu calls {s["menu"]}')
                if side == 'root':
                    continue
                if not s['hitInVisual'] or not s['surface']:
                    bad.append(f'{name} {vp} {side}: hit-test lands on {s["hitClass"]}, not the visual surface')
                if not s['prevented']:
                    bad.append(f'{name} {vp} {side}: browser menu not suppressed')
                if s['clickEffects'] != today['effects']:
                    bad.append(f'{name} {vp} {side}: click effects {s["clickEffects"]} != empty-space click today {today["effects"]}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{n} contextmenu dispatches (6 modes x 2 sizes x 4 strips + root) reached showContextMenu once each; strip clicks == empty-space click today {today["effects"]}; '
            f'padding 32 yielded (F3) in {yielded}')


# ─── P05 (T5) ───────────────────────────────────────────────────────

def pure(calls):
    """Call src/padding.ts directly (tests/padding_pure.cjs)."""
    out = subprocess.run(['node', str(HERE / 'padding_pure.cjs')], input=json.dumps(calls), capture_output=True, text=True, check=True)
    results = json.loads(out.stdout)
    for c, r in zip(calls, results):
        if not r['ok']:
            raise Fail(f"{c['fn']} threw {r['error']}")
    return [r['value'] for r in results]


def yield_axis(a, b, room, today, minimum):
    """Reference for the rule (written from the rule statement, not from src/padding.ts)."""
    if a + b <= today:
        return a, b
    floor = min(minimum, max(0, room - today))
    allowed = max(today, room - floor)
    if a + b <= allowed:
        return a, b
    first = (a * allowed) // (a + b)
    return first, min(b, allowed - first)


def tb_floor(width):
    """Content width (inside today's 12 px sides) the ladder rung needs: padding may not push the
    card's content under the rung it sits on (260 / 200 / 140 px card widths)."""
    for rung in LADDER:
        if width >= rung:
            return rung - 24
    return max(0, width - 24)


@case('P05', 'T5: starvation rule: TB never crosses its ladder rung; ABC keeps min(120x60, today); never below today')
def p05(rig):
    fx = render.load_fixtures()
    bad, n, f3_yields = [], 0, []
    folded = []   # round 4: renders where rows left out are counted in "N more" (reported, not lost)
    requests = [{s: 64 for s in SIDES}, {'top': 0, 'right': 64, 'bottom': 40, 'left': 10}, {'top': 30, 'right': 0, 'bottom': 0, 'left': 30}]
    # Time breakdown: left read back from the translate, the ladder state (visible non-tick texts)
    # must equal the default render's at the same width
    for (w, h) in [(1024, 560), (360, 520), (270, 300), (262, 300), (230, 300), (205, 300), (170, 300), (145, 300), (130, 300), (100, 200)]:
        for req in requests:
            rig.mount(fx['styled-a']['rows'], render.deep_merge(fx['styled-a'].get('objects', {}), pad(**req)), 'light', (w, h))
            g = rig.geom('tb')
            hq = hold_request(req, TB_DEFAULTS)
            left, right = yield_axis(hq['left'], hq['right'], w, 24, tb_floor(w))
            # fix round 1 (F1): sides moved off their default are then held at the 4 px stroke
            left, right = hold_axis(left, right, req['left'], req['right'], TB_DEFAULTS['left'], TB_DEFAULTS['right'])
            top_want, _ = hold_axis(req['top'], req['bottom'], req['top'], req['bottom'], TB_DEFAULTS['top'], TB_DEFAULTS['bottom'])
            got_left = g['translate'][0] + 12 if g['translate'] else 12
            got_top = g['translate'][1] + 8 if g['translate'] else 8
            n += 1
            if got_left != left or got_top != top_want:
                bad.append(f'tb {w}x{h} {req}: left/top {got_left}/{got_top}, rule says {left}/{top_want}')
            if req['left'] + req['right'] > 24 and left + right < 24:
                bad.append(f'tb {w}x{h} {req}: reference yields below 24')
            # the padded card lays out like a default card as wide as its content box plus today's
            # 24 px; that card must sit on the same ladder rung and show the same texts
            eq_w = w - (left + right - 24)
            rung = lambda x: next((r for r in LADDER if x >= r), 0)
            if left + right > 24 and rung(eq_w) != rung(w):
                bad.append(f'tb {w}x{h} {req}: content box of a {eq_w} px card crosses the {rung(w)} px rung')
            texts = g['texts']
            rig.mount(fx['styled-a']['rows'], fx['styled-a'].get('objects', {}), 'light', (eq_w, h))
            eq = rig.geom('tb')
            eq_texts = eq['texts']
            # Round 4 (coordinator ruling, the 9ad7f2c fold): a row left out and counted in the "N more" line is
            # REPORTED, not lost. The floor: the texts outside the rows equal the default card's; every row shown
            # shows as many texts as on the default card; every row of the default card is shown or counted (rows
            # shown + N more equal on both cards). A row shown with fewer texts, or a row neither shown nor
            # counted, still fails. Without a fold on either card this is the old equal-count rule.
            pr, er = g['rowTexts'], eq['rowTexts']
            if eq_texts != texts and not (g['more'] or eq['more']):
                bad.append(f'tb {w}x{h} {req}: {texts} visible texts, a default {eq_w} px card shows {eq_texts}')
            elif eq_texts != texts or g['more'] != eq['more']:
                if g['other'] != eq['other']:
                    bad.append(f'tb {w}x{h} {req}: {g["other"]} texts outside the rows, a default {eq_w} px card shows {eq["other"]}')
                if any(er.get(k) != v for k, v in pr.items()):
                    bad.append(f'tb {w}x{h} {req}: a row shown with other texts than on a default {eq_w} px card {pr} vs {er}')
                if len(pr) + g['more'] != len(er) + eq['more']:
                    bad.append(f'tb {w}x{h} {req}: {len(pr)} rows shown + {g["more"]} more, a default {eq_w} px card {len(er)} + {eq["more"]} more')
                else:
                    folded.append(f'{w}x{h} {req["top"]}/{req["right"]}/{req["bottom"]}/{req["left"]}: {len(pr)} rows + {g["more"]} more ({texts} texts) vs {len(er)} + {eq["more"]} ({eq_texts})')
    # ABC: the layer's computed padding against the rule
    for name in ('abc-split', 'abc-state'):
        fixture, objects, _, _ = modes()[name]
        for (w, h) in [(1024, 560), (360, 520), (240, 200), (200, 120), (160, 90), (140, 70), (100, 60), (20, 12)]:
            for req in requests:
                rig.mount(fixture['rows'], render.deep_merge(objects, pad(**req)), 'light', (w, h))
                g = rig.geom('abc')
                room_w, room_h = g['border']['w'], g['border']['h']
                hq = hold_request(req, ABC_DEFAULTS)
                left, right = yield_axis(hq['left'], hq['right'], room_w, 24, MIN_W)
                top, bottom = yield_axis(hq['top'], hq['bottom'], room_h, 16, MIN_H)
                left, right = hold_axis(left, right, req['left'], req['right'], ABC_DEFAULTS['left'], ABC_DEFAULTS['right'])
                top, bottom = hold_axis(top, bottom, req['top'], req['bottom'], ABC_DEFAULTS['top'], ABC_DEFAULTS['bottom'])
                held = lambda side, v: v if req[side] == ABC_DEFAULTS[side] else max(v, STROKE)
                want = {'top': top, 'right': right, 'bottom': bottom, 'left': left}
                n += 1
                if g['pad'] != want:
                    # fix round 1 (F3): the body may yield further, never past min(request, default). Fix round 5
                    # (item 1, Codex review at 11bf1e3): an explanatory state yields by the same policy (it used to keep
                    # the requested padding and clip its message), so the state takes the same allowance.
                    lo = {k: min(want[k], held(k, min(req[k], ABC_DEFAULTS[k]))) for k in SIDES}
                    if all(lo[k] <= g['pad'][k] <= want[k] for k in SIDES):
                        f3_yields.append(f'{name} {w}x{h} {req}')
                    else:
                        bad.append(f'{name} {w}x{h} {req}: applied {g["pad"]}, rule says {want}')
                content_w = room_w - g['pad']['left'] - g['pad']['right']
                content_h = room_h - g['pad']['top'] - g['pad']['bottom']
                floor_w = min(MIN_W, max(0, room_w - 24)) if req['left'] + req['right'] > 24 else 0
                floor_h = min(MIN_H, max(0, room_h - 16)) if req['top'] + req['bottom'] > 16 else 0
                if content_w < floor_w - 1 or content_h < floor_h - 1:
                    bad.append(f'{name} {w}x{h} {req}: content {content_w}x{content_h} under floor {floor_w}x{floor_h}')
    # Where the rule yields all the way back the content DOM is the default render's: ABC at 140x70
    # (today's content box 116x54 is under 120x60) and Time breakdown under its last rung (130 px).
    same, total = 0, 0
    for name, size, extra in [('abc-split', (140, 70), {}), ('abc-rows', (140, 70), {}), ('abc-twin', (140, 70), {}), ('abc-state', (140, 70), {}),
                              ('tb-three', (130, 300), {'top': 8, 'bottom': 0}), ('tb-many', (130, 300), {'top': 8, 'bottom': 0})]:
        fixture, objects, _, _ = modes()[name]
        doms = []
        for objs in (objects, render.deep_merge(objects, pad(**dict({s: 64 for s in SIDES}, **extra)))):
            rig.mount(fixture['rows'], objs, 'light', size)
            doms.append(rig.page.evaluate('tbSerialize()'))
        total += 1
        if doms[0] != doms[1]:
            bad.append(f'{name} {size}: DOM changed when 64 px sides yielded back to today')
        else:
            same += 1
    grid = [(a, b, room, today, minimum) for today, minimum in ((24, MIN_W), (16, MIN_H), (24, 236), (24, 176), (24, 116))
            for a, b in ((64, 64), (10, 64), (64, 0), (0, 25), (13, 12), (12, 12), (1, 63))
            for room in (0, 5, 16, 20, 23, 24, 25, 40, 100, 143, 144, 145, 151, 152, 260, 300, 1024)]
    got = pure([{'fn': 'yieldAxis', 'args': list(g)} for g in grid])
    bad += [f'yieldAxis{g} = {v}, rule says {list(yield_axis(*g))}' for g, v in zip(grid, got) if v != list(yield_axis(*g))]
    bad += [f'yieldAxis{g} = {v} yields below today' for g, v in zip(grid, got) if g[0] + g[1] > g[3] and sum(v) < g[3]]
    widths = [0, 50, 139, 140, 141, 199, 200, 259, 260, 1024]
    gotf = pure([{'fn': 'tbWidthFloor', 'args': [w]} for w in widths])
    bad += [f'tbWidthFloor({w}) = {v}, rule says {tb_floor(w)}' for w, v in zip(widths, gotf) if v != tb_floor(w)]
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{n} applied-padding checks match the rule (TB at 10 widths lays out like a default card of its content width, same rung, same texts); {same}/{total} modes keep the default DOM '
            f'where 64 px yields back; pure yieldAxis on {len(grid)} points, tbWidthFloor on {len(widths)}; '
            f'sides held at the 4 px stroke when moved (F1); body yielded further (F3) in {len(f3_yields)}: {f3_yields[:4]}; '
            f'rows left out counted in "N more" (reported, round 4) in {len(folded)}: {folded[:6]}')


# ─── P06 (T6) ───────────────────────────────────────────────────────

@case('P06', 'T6: odd persisted values clamp safely (negative, > 64, fraction, NaN, Infinity, text, null)')
def p06(rig):
    def odd_cases(d):
        return [
            ('negative', 'c.objects.contentPadding = {top: -5, right: -0.4, bottom: -1e9, left: -64}', {'top': 0, 'right': 0, 'bottom': 0, 'left': 0}),
            ('over', 'c.objects.contentPadding = {top: 65, right: 1e9, bottom: 64.4, left: 100}', {'top': 64, 'right': 64, 'bottom': 64, 'left': 64}),
            ('fraction', 'c.objects.contentPadding = {top: 7.6, right: 12.5, bottom: 0.49, left: 31.5}', {'top': 8, 'right': 13, 'bottom': 0, 'left': 32}),
            ('nan', 'c.objects.contentPadding = {top: NaN, right: NaN, bottom: NaN, left: NaN}', d),
            ('infinity', 'c.objects.contentPadding = {top: Infinity, right: -Infinity, bottom: 3, left: 3}', {'top': 64, 'right': 0, 'bottom': 3, 'left': 3}),
            ('text', 'c.objects.contentPadding = {top: "20", right: "abc", bottom: "", left: true}', d),
            ('null', 'c.objects.contentPadding = {top: null, right: null, bottom: null, left: null}', d),
            ('partial', 'c.objects.contentPadding = {left: 0}', dict(d, left=0)),
        ]
    bad, renders, sets = [], 0, 0
    for mode in ('tb-many', 'tb-three', 'abc-split', 'abc-rows', 'abc-twin'):
        fixture, objects, _, surface = modes()[mode]
        d = TB_DEFAULTS if surface == 'tb' else ABC_DEFAULTS
        for label, js, want in odd_cases(d):
            sets += 1
            rig.mount(fixture['rows'], objects, 'light', 'wide', before=js)
            odd = rig.page.evaluate('tbSerialize()')
            html = rig.page.evaluate("document.getElementById('host').outerHTML")
            g = rig.geom(surface)
            rig.mount(fixture['rows'], render.deep_merge(objects, pad(**want)), 'light', 'wide')
            clean = rig.page.evaluate('tbSerialize()')
            renders += 2
            if odd != clean:
                bad.append(f'{mode} {label}: DOM differs from the clean {want} render')
            if 'NaN' in html or 'Infinity' in html:
                bad.append(f'{mode} {label}: NaN/Infinity reached the rendered DOM')
            if want == d and (g.get('transform') or g.get('titleTransform') or g.get('inline')):
                bad.append(f'{mode} {label}: default result wrote an attribute ({g.get("transform")}, {g.get("titleTransform")}, {g.get("inline")})')
            # fix round 1: a side moved off its default is held at the 4 px stroke (F1); the body
            # may yield further toward min(request, default) (F3)
            held = {k: want[k] if want[k] == d[k] else max(want[k], STROKE) for k in SIDES}
            lo = {k: held[k] if want[k] <= d[k] else d[k] for k in SIDES}
            if surface == 'abc' and g['pad'] != held and not all(lo[k] <= g['pad'][k] <= held[k] for k in SIDES):
                bad.append(f'{mode} {label}: layer padding {g["pad"]}, want {held}')
    pv = [(-1, 8, 0), (0, 8, 0), (0.5, 8, 1), (1.49, 8, 1), (63.5, 8, 64), (64.4, 8, 64), (65, 8, 64), ('@@NaN', 8, 8),
          ('@@Inf', 8, 64), ('@@-Inf', 8, 0), ('5', 12, 12), (None, 12, 12), ('@@undef', 12, 12), ('@@true', 12, 12), (-0.4, 8, 0)]
    got = pure([{'fn': 'clampPadding', 'args': [v, f]} for v, f, _ in pv])
    bad += [f'clampPadding({v}, {f}) = {g}, want {w}' for (v, f, w), g in zip(pv, got) if g != w]
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return f'{sets} odd-value sets (8 kinds x 5 modes) == their clean integers in DOM, no NaN/Infinity, defaults write nothing; {len(pv)} pure clampPadding points'


# ─── P07 (T7) ───────────────────────────────────────────────────────

COMPOSE_TB = """(p) => {
  const s = document.querySelector('svg.time-breakdown');
  const sr = s.getBoundingClientRect();
  const L = sr.left + p.left, T = sr.top + p.top;
  const at = e => { if (!e) return null; const b = e.getBoundingClientRect(); return { dx: +(b.left - L).toFixed(2), dy: +(b.top - T).toFixed(2) }; };
  const rows = s.querySelector(':scope > g > g');
  return { title: at(s.querySelector('.time-breakdown-title')), rows: at(rows) };
}"""

COMPOSE_ABC = """() => {
  const c = document.querySelector('.tb-abc-layer');
  const cs = getComputedStyle(c), px = v => parseFloat(v);
  const r = c.getBoundingClientRect();
  const L = r.left + c.clientLeft + px(cs.paddingLeft), T = r.top + c.clientTop + px(cs.paddingTop);
  const e = c.querySelector('.tb-abc'); const s = getComputedStyle(e), b = e.getBoundingClientRect();
  return { padding: [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft].join(' '), dx: +(b.left - L).toFixed(2), dy: +(b.top - T).toFixed(2) };
}"""


@case('P07', 'T7: no pre-existing padding property; title, rows and ABC body keep their offset from the padded box')
def p07(rig):
    main_caps = json.loads(subprocess.run(['git', '-C', str(REPO), 'show', f'{MAIN_REF}:capabilities.json'], capture_output=True, text=True, check=True).stdout)
    here_caps = json.loads((REPO / 'capabilities.json').read_text())
    pre = [f'{o}.{p}' for o, obj in main_caps['objects'].items() for p in obj.get('properties', {}) if 'padding' in (o + p).lower() or 'inset' in (o + p).lower()]
    here = [f'{o}.{p}' for o, obj in here_caps['objects'].items() for p in obj.get('properties', {}) if ('padding' in (o + p).lower() or 'inset' in (o + p).lower()) and o != 'contentPadding']
    check(not pre and not here, f'pre-existing padding-like properties: main {pre}, here {here}')
    fx = render.load_fixtures()
    title = {'titleSettings': {'showTitle': True, 'titleText': 'Hours by team'}}
    bad, clamp = [], []
    rig.mount(fx['three-seg']['rows'], title, 'light', 'wide')
    d = rig.page.evaluate(COMPOSE_TB, TB_DEFAULTS)
    for value in (0, 32):
        p = {s: value for s in SIDES}
        rig.mount(fx['three-seg']['rows'], render.deep_merge(title, pad(**p)), 'light', 'wide')
        # fix round 1 (F1): the padded box is the applied one (moved sides held at the 4 px stroke)
        p = {s: (value if value == TB_DEFAULTS[s] else max(value, STROKE)) for s in SIDES}
        v = rig.page.evaluate(COMPOSE_TB, p)
        if v['rows'] != d['rows']:
            bad.append(f'rows pad {value}: offset from the padded box {v["rows"]} != default {d["rows"]}')
        want_title = dict(d['title'])
        if p['top'] - 8 < -4:  # the title's top clamp: its baseline never rises above its font size
            want_title['dy'] = round(d['title']['dy'] + (-4 - (p['top'] - 8)), 2)
        if value != TB_DEFAULTS['top']:  # F1: a moved top never puts the title under the top stroke
            want_title['dy'] = max(want_title['dy'], STROKE - p['top'])
            clamp.append(f'pad {value}: title {want_title["dy"] - d["title"]["dy"]:+.0f} px')
        if v['title'] != want_title:
            bad.append(f'title pad {value}: offset {v["title"]} != {want_title}')
    rig.mount(pareto_rows(), abc_objects('split'), 'light', 'wide')
    d = rig.page.evaluate(COMPOSE_ABC)
    for value in (0, 32):
        rig.mount(pareto_rows(), render.deep_merge(abc_objects('split'), pad(**{s: value for s in SIDES})), 'light', 'wide')
        v = rig.page.evaluate(COMPOSE_ABC)
        if v != d:
            bad.append(f'abc body pad {value}: {v} != default {d}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return f'no padding/inset property on {MAIN_REF} or here besides contentPadding; rows/ABC body offset unchanged at 0 and 32; title clamp {clamp}'


# ─── P08 pane ───────────────────────────────────────────────────────

@case('P08', 'pane: Content padding card in both modes, four 0..64 NumUpDowns named from resource strings')
def p08(rig):
    fx = render.load_fixtures()
    caps = json.loads((REPO / 'capabilities.json').read_text())['objects'].get('contentPadding')
    check(caps and caps.get('displayName') == 'Content padding' and caps.get('displayNameKey') in STR, f'capabilities contentPadding: {caps}')
    for s in SIDES:
        prop = caps['properties'].get(s, {})
        check(prop.get('displayName') and prop.get('type') == {'numeric': True}, f'capabilities contentPadding.{s}: {prop}')
        check(prop.get('displayNameKey') in STR, f'{s} displayNameKey {prop.get("displayNameKey")} missing from resources')
    bad = []
    for label, rows, objects, d in (('time breakdown', fx['three-seg']['rows'], {}, TB_DEFAULTS), ('abc', pareto_rows(), abc_objects('rows'), ABC_DEFAULTS),
                                    ('abc partial', pareto_rows(), render.deep_merge(abc_objects('rows'), pad(left=3)), dict(ABC_DEFAULTS, left=3))):
        markers = dict(STR, **{k: f'<{k}>' for k in STR if k.startswith('ContentPadding_')})
        rig.mount(rows, objects, 'light', 'narrow', strings=markers)
        model = json.loads(rig.page.evaluate('JSON.stringify(TBH.instances.host.visual.getFormattingModel())'))
        cards = [c for c in model['cards'] if c['uid'] == 'contentPadding-card']
        if len(cards) != 1:
            bad.append(f'{label}: {len(cards)} contentPadding cards')
            continue
        card = cards[0]
        if card['displayName'] != '<ContentPadding_Card>':
            bad.append(f'{label}: card name {card["displayName"]}')
        slices = [s for g in card['groups'] for s in g['slices']]
        got = [(s['displayName'], s['control']['properties']['descriptor']['objectName'], s['control']['properties']['descriptor']['propertyName'], s['control']['properties']['value'],
                s['control']['properties'].get('options', {}).get('minValue', {}).get('value'), s['control']['properties'].get('options', {}).get('maxValue', {}).get('value')) for s in slices]
        want = [(f'<ContentPadding_{s.capitalize()}>', 'contentPadding', s, d[s], 0, 64) for s in SIDES]
        if got != want:
            bad.append(f'{label}: slices {got}')
    check(not bad, f'{len(bad)} problems: {bad[:4]}')
    return 'card present in both modes, names resolved from resource keys, values 8/12/0/12 (Time breakdown) and 8/12/8/12 (ABC), a set side kept, validators 0..64'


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
        rig = Rig(browser, bundle)
        for cid, title, fn in CASES:
            if only and cid not in only:
                continue
            t0 = time.perf_counter()
            try:
                detail = fn(rig)
                ok = True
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
    print(f"PADDING CASES: {passed}/{len(results)} passed")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if passed == len(results) and results else 1)


if __name__ == '__main__':
    main()
