#!/usr/bin/env python3
"""The named ABC Classification cases (#1140), ported from pbiProgressBarCard feat/abc-classification
@ fb3b3d8 and adapted to Time Breakdown: the ranking value is the Total when bound, else the row's
segment sum (src/abc.ts bindAbc); "Progress" mode is "Time breakdown"; Value Settings are the
Time Breakdown card's Category label font and Value unit. B01-B18 base, S01-S15 style/folding,
L01-L06 licensing in ABC mode, C01-C10 (no C08), R01-R06, F01-F05 and X01-X07 as in the source.

Pure cases call the real src/abc.ts / src/abcRenderers.ts formatters through tests/abc_pure.cjs.
Rendered cases mount the real bundle (node tests/build.cjs) in the synthetic host (tests/host.js)
and drive real DOM events. Expected class membership comes from the INDEPENDENT reference
(tests/abc_reference.py) and is compared with what the rendered marks actually select
(cat:<original index> identities).

  python3 tests/abc_tests.py [--only B07,S04] [--json OUT]
Exit 0 only when every selected case passes.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows, segment_rows, with_tb_fields  # noqa: E402
import abc_reference as ref  # noqa: E402
from overlap_check import JS as OVERLAP_JS  # noqa: E402

HERE = Path(__file__).resolve().parent
STR = render.strings()
DEFAULTS = {'aCut': 80, 'bCut': 95, 'rule': 'before', 'rowLimit': 6}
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


def close(a, b, tol=1e-9):
    return a is not None and b is not None and abs(a - b) <= tol


# ─── pure side ──────────────────────────────────────────────────────

def pure(calls):
    out = subprocess.run(['node', str(HERE / 'abc_pure.cjs')], input=json.dumps(calls), capture_output=True, text=True, check=True)
    results = json.loads(out.stdout)
    for c, r in zip(calls, results):
        if not r['ok']:
            raise Fail(f"{c['fn']} threw {r['error']}")
    return [r['value'] for r in results]


def rows_of(values, labels=None):
    return [{'index': i, 'label': (labels[i] if labels else f'r{i}'), 'value': v} for i, v in enumerate(values)]


def classify(values, labels=None, **settings):
    s = dict(DEFAULTS, **settings)
    return pure([{'fn': 'classifyAbc', 'args': [rows_of(values, labels), 0, s]}])[0]


def members(model):
    return {c: model['classes'][c]['members'] for c in 'ABC'}


def keys(indexes):
    return sorted(f'cat:{i}' for i in indexes)


# ─── rendered side ──────────────────────────────────────────────────

PROBE = """() => {
  const inst = TBH.instances.host, r = inst.receipts;
  const body = document.querySelector('.tb-abc');
  const container = document.querySelector('.tb-abc-layer');
  return {
    abcMode: !!document.querySelector('.tb-abc-layer'),
    style: body ? (body.className.match(/tb-abc-style-(\\w+)/) || [])[1] : null,
    bodies: document.querySelectorAll('.tb-abc').length,
    state: (document.querySelector('.tb-abc-state-text') || {}).textContent || null,
    notices: Array.from(document.querySelectorAll('.tb-abc-notice')).map(e => e.textContent),
    marks: Array.from(document.querySelectorAll('.tb-abc-mark')).map(e => ({ label: e.getAttribute('aria-label'), cls: e.className, text: e.textContent, tab: e.tabIndex, role: e.getAttribute('role'), data: Object.assign({}, e.dataset) })),
    started: r.started, finished: r.finished, failed: r.failed, persist: r.persistCalls, notices2: r.licenceNotices,
    display: inst.root.style.display, progressRows: document.querySelectorAll('svg.time-breakdown g[data-key]').length,
    text: container ? container.textContent : '', containerClass: container ? container.className : null,
  };
}"""

ACT = """([i, type, mods]) => {
  const r = TBH.instances.host.receipts;
  const b = { s: r.selectCalls.length, c: r.contextMenus.length, t: r.tooltipShows.length };
  const e = document.querySelectorAll('.tb-abc-mark')[i];
  const rect = e.getBoundingClientRect();
  const init = { bubbles: true, cancelable: true, clientX: rect.x + 2, clientY: rect.y + 2,
    ctrlKey: !!mods.ctrl, metaKey: !!mods.meta, shiftKey: !!mods.shift };
  if (type === 'key') e.dispatchEvent(new KeyboardEvent('keydown', Object.assign({ key: mods.key }, init)));
  else e.dispatchEvent(new MouseEvent(type, init));
  return { select: r.selectCalls.slice(b.s), menu: r.contextMenus.slice(b.c), tip: r.tooltipShows.slice(b.t) };
}"""

TEXT_JS = """() => {
  const card = document.querySelector('.tb-abc-layer');
  const root = document.querySelector('.tb-abc');
  if (!root) return { problems: ['no .tb-abc rendered'], texts: 0, truncatedNames: 0, visibleBody: false };
  const rs = getComputedStyle(root), rb = root.getBoundingClientRect(), cb = card.getBoundingClientRect();
  const visibleBody = rb.width > 20 && rb.height > 20 && rs.display !== 'none' && rs.visibility !== 'hidden' && parseFloat(rs.opacity) > 0;
  const ctx = document.createElement('canvas').getContext('2d');
  const problems = [], boxes = [];
  let truncatedNames = 0;
  const leaves = Array.from(card.querySelectorAll('.tb-abc *, .tb-abc-notice, .tb-abc-source')).filter(e =>
    Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim()));
  for (const e of leaves) {
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden') continue;
    const t = e.textContent.trim().slice(0, 24);
    if (r.left < cb.left - 0.5 || r.right > cb.right + 0.5) problems.push('clipped-x "' + t + '"');
    const truncated = e.scrollWidth > e.clientWidth + 1 && cs.overflow === 'hidden';
    if (truncated) {
      if (e.classList.contains('tb-abc-name')) truncatedNames++;
      else problems.push('truncated "' + t + '"');
    } else {
      ctx.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
      const longest = Math.max(0, ...e.textContent.split(/\\s+/).filter(Boolean).map(w => ctx.measureText(w).width));
      if (cs.display !== 'inline' && r.width + 1 < longest) problems.push('word broken "' + t + '" ' + r.width.toFixed(0) + '<' + longest.toFixed(0));
    }
    boxes.push([e, r]);
  }
  // An inline element that wraps has one box per line; its bounding rect is the union of
  // those lines and would "overlap" text that follows it on its last line. Compare line boxes.
  const lineBoxes = (e, r) => getComputedStyle(e).display === 'inline' ? Array.from(e.getClientRects()) : [r];
  const hit = (ea, a, eb, b) => lineBoxes(ea, a).some(x => lineBoxes(eb, b).some(y =>
    Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1));
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const [ea, a] = boxes[i], [eb, b] = boxes[j];
    if (ea.contains(eb) || eb.contains(ea)) continue;
    const w = hit(ea, a, eb, b) ? 2 : 0, h = 2;
    if (w > 1 && h > 1) problems.push('overlap "' + ea.textContent.slice(0, 16) + '" x "' + eb.textContent.slice(0, 16) + '"');
  }
  return { problems, texts: boxes.length, truncatedNames, visibleBody };
}"""

VIS_JS = """() => {
  const root = document.querySelector('.tb-abc');
  if (!root) return { ok: false, reasons: ['no .tb-abc'], rect: null };
  const reasons = [];
  let opacity = 1;
  for (let e = root; e && e.nodeType === 1; e = e.parentElement) {
    const cs = getComputedStyle(e);
    if (cs.display === 'none') reasons.push('display:none on ' + e.className);
    if (cs.visibility === 'hidden' || cs.visibility === 'collapse') reasons.push('visibility on ' + e.className);
    opacity *= parseFloat(cs.opacity);
    if (/opacity\(\s*0(\.0*)?%?\s*\)/.test(cs.filter) || /brightness\(\s*0(\.0*)?%?\s*\)/.test(cs.filter)) reasons.push('filter ' + cs.filter + ' on ' + e.className);
    if (cs.clipPath && cs.clipPath !== 'none' && /inset\(\s*50%|circle\(\s*0/.test(cs.clipPath)) reasons.push('clip-path ' + cs.clipPath);
    if (cs.clip && cs.clip !== 'auto' && /rect\(\s*0(px)?[ ,]+0(px)?[ ,]+0(px)?[ ,]+0/.test(cs.clip)) reasons.push('clip ' + cs.clip);
  }
  if (opacity < 0.05) reasons.push('opacity ' + opacity);
  const r = root.getBoundingClientRect();
  if (!(r.width > 20 && r.height > 20)) reasons.push('box ' + r.width + 'x' + r.height);
  return { ok: !reasons.length, reasons, rect: { x: Math.max(0, r.left), y: Math.max(0, r.top), width: Math.min(r.width, innerWidth - Math.max(0, r.left)), height: Math.min(r.height, innerHeight - Math.max(0, r.top)) } };
}"""

STYLES_JS = """() => Array.from(document.querySelectorAll('.tb-abc [style]')).map(e => [e.className, e.getAttribute('style')])"""


# Times the visual's own update(). Fix round 4 (item 5): the harness bundle exports Visual from a module
# namespace (read only), so its prototype is patched; the packaged bundle's ReviewVisual.Visual is a factory
# (p.create) whose prototype has no update, so it is replaced by one that wraps each constructed instance.
# Before this round only the prototype was patched: on the packaged bundle B18/C04 summed an empty list to
# 0 ms (update_total() now refuses that).
UPDATE_TIMER = """() => { const V = window.ReviewVisual.Visual; window.__tbUpdateMs = [];
  const timed = (u) => function (o) { const t = performance.now(); try { return u.call(this, o); } finally { window.__tbUpdateMs.push(Math.round(performance.now() - t)); } };
  if (V.prototype && typeof V.prototype.update === 'function') { V.prototype.update = timed(V.prototype.update); return 'prototype'; }
  window.ReviewVisual.Visual = function (o) { const v = new V(o); v.update = timed(v.update); return v; };
  if (window.ReviewVisual.Visual === V) throw new Error('UPDATE_TIMER: Visual is neither a class nor replaceable');
  return 'factory'; }"""


class Rig:
    def __init__(self, browser, bundle):
        self.browser, self.bundle = browser, bundle
        self.ctx = None

    def mount(self, rows, objects, theme='light', vp='narrow', before=None, **extra):
        self.close()
        width, height = render.VIEWPORTS[vp] if isinstance(vp, str) else vp
        config = render.deep_merge({'width': width, 'height': height, 'rows': rows, 'objects': objects, 'strings': STR}, render.THEMES[theme])
        config.update(extra)
        self.ctx, self.page, self.errors = render.make_page(self.browser, width, height, self.bundle)
        if before:
            self.page.evaluate(before)
        # visual.update() time inside the page, apart from the harness's own cost (the config's rows
        # cross the Playwright channel inside mount_ms: at 30,000 rows that is most of it)
        self.page.evaluate(UPDATE_TIMER)
        t0 = time.perf_counter()
        self.page.evaluate('c => TBH.mountVisual(c)', config)
        self.mount_ms = (time.perf_counter() - t0) * 1000
        self.update_ms = self.page.evaluate('window.__tbUpdateMs || []')
        self.page.evaluate('TBH.settle()')
        return self.probe()

    def update(self, **change):
        self.page.evaluate('c => TBH.updateVisual("host", c)', change)
        self.page.evaluate('TBH.settle()')
        return self.probe()

    def probe(self):
        p = self.page.evaluate(PROBE)
        p['pageErrors'] = list(self.errors)
        return p

    def act(self, i, type='click', **mods):
        return self.page.evaluate(ACT, [i, type, mods])

    def descriptors(self):
        return self.page.evaluate('TBH.formattingDescriptors()')

    def overlap(self):
        return self.page.evaluate(OVERLAP_JS)

    def text_bounds(self, min_texts=4):
        r = self.page.evaluate(TEXT_JS)
        check(r['visibleBody'], 'ABC body is not visible')
        check(r['texts'] >= min_texts, f"only {r['texts']} visible text boxes")
        self.visible()
        return r

    def visible(self):
        """Really visible: no hiding display/visibility/opacity/filter/clip on the body or any
        ancestor, a real box, and the body's pixels are not one flat colour."""
        v = self.page.evaluate(VIS_JS)
        check(v['ok'], f"ABC body not visible: {v['reasons'][:3]}")
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(self.page.screenshot(clip=v['rect']))).convert('RGB')
        colours = img.getcolors(maxcolors=1 << 20) or []
        total = img.width * img.height
        top = max(colours)[0] if colours else total
        inked = total - top
        check(inked >= max(50, 0.003 * total), f'ABC body region is blank: {inked} of {total} pixels differ from the background')
        return inked

    def shot(self):
        from io import BytesIO
        from PIL import Image
        return Image.open(BytesIO(self.page.screenshot())).convert('RGB')

    def rect(self, selector, i=0):
        return self.page.evaluate("([s, i]) => { const e = document.querySelectorAll(s)[i]; if (!e) return null; const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height}; }", [selector, i])

    def aria_names(self):
        loc = self.page.locator('.tb-abc-mark')
        out = []
        for i in range(loc.count()):
            snap = loc.nth(i).aria_snapshot()
            found = re.search(r'button "((?:[^"\\]|\\.)*)"', snap)
            out.append(found.group(1).replace('\\"', '"') if found else snap)
        return out

    def styles(self):
        return self.page.evaluate(STYLES_JS)

    def close(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None


def update_total(rig, what):
    """The visual's own update() time for the last mount. Fix round 4 (item 5): an empty record (the timer
    never reached the visual, as on a packaged bundle before this round) fails loudly instead of summing to 0."""
    check(len(rig.update_ms) >= 1, f'{what}: no visual.update time was recorded (update_ms {rig.update_ms}): the timing gate cannot read 0 as a pass')
    return sum(rig.update_ms)


def healthy(p):
    check(not p['pageErrors'], f"page errors {p['pageErrors']}")
    check(not p['failed'], f"renderingFailed {p['failed']}")
    check(p['finished'] == p['started'] and p['started'] > 0, f"rendering events started {p['started']} finished {p['finished']}")


def mark_class(m):
    if (m.get('data') or {}).get('abcClass'):
        return m['data']['abcClass']
    found = re.search(r'Class ([ABC])\)?$', m['label'] or '')
    return found.group(1) if found else None


def mark_name(m):
    if (m.get('data') or {}).get('abcName') is not None:
        return m['data']['abcName']
    return re.sub(r' \(Class [ABC]\)$', '', m['label'] or '')


def selections_by_class(rig, p, kinds=None):
    """Click every mark; return {cls: [sorted keys per mark]} plus per-mark records."""
    by, records = {'A': [], 'B': [], 'C': []}, []
    for i, m in enumerate(p['marks']):
        res = rig.act(i)
        check(len(res['select']) == 1, f"mark {m['label']} made {len(res['select'])} select calls")
        call = res['select'][0]
        check(call['isArray'], f"mark {m['label']} selected a single id, not an array")
        cls = mark_class(m)
        records.append((m, sorted(call['keys'])))
        if kinds is None or any(k in m['cls'] for k in kinds):
            by[cls].append(sorted(call['keys']))
    return by, records


def ref_model(rows):
    """Expected model for rendered rows from the INDEPENDENT reference (tests/abc_reference.py), ranked
    with the host's identity keys as the visual ranks them. Never the production classifier (Y2)."""
    return ref.classify([r['total'] for r in rows], [r['category'] for r in rows], keys=[f'cat:{i}' for i in range(len(rows))])


# Z1: production vs reference, field by field. Shares and cumulative positions (0..1) agree within
# SHARE_TOL absolute; value sums within VALUE_REL relative (exact for these integer fixtures); counts,
# classes, ranks and member identities exactly; None only where the other side is None.
SHARE_TOL = 1e-10
VALUE_REL = 1e-12


def same_value(a, b):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= VALUE_REL * max(abs(a), abs(b))


def same_share(a, b):
    return a is not None and b is not None and abs(a - b) <= SHARE_TOL


def diff_fields(where, prod, want, exact=(), values=(), shares=()):
    bad = [f'{where}.{k}: {prod.get(k)!r} vs reference {want.get(k)!r}' for k in exact if prod.get(k) != want.get(k)]
    bad += [f'{where}.{k}: {prod.get(k)!r} vs reference {want.get(k)!r}' for k in values if not same_value(prod.get(k), want.get(k))]
    bad += [f'{where}.{k}: {prod.get(k)!r} vs reference {want.get(k)!r}' for k in shares if not same_share(prod.get(k), want.get(k))]
    return bad


def pareto_expected():
    """The pareto fixture's model from PRODUCTION classifyAbc, proven field by field against the
    independent reference first (rows: index, rank, class, value, share, cumBefore/cumAfter; classes:
    count, members, value sum, item/value share, concentration; total). Cases then check production."""
    rows = pareto_rows()
    want = ref_model(rows)
    prod = classify([r['total'] for r in rows], [r['category'] for r in rows])
    check(len(prod['rows']) == len(want['rows']), 'production row count differs from the reference')
    bad = []
    for p, w in zip(prod['rows'], want['rows']):
        bad += diff_fields(f"row {w['rank']}", p, w, exact=('index', 'rank', 'cls'), values=('value',), shares=('share', 'cumBefore', 'cumAfter'))
    for c in 'ABC':
        bad += diff_fields(f'class {c}', prod['classes'][c], want['classes'][c], exact=('count', 'members'), values=('valueSum', 'concentration'), shares=('itemShare', 'valueShare'))
    bad += diff_fields('model', prod, want, exact=('itemCount',), values=('valueTotal',))
    check(not bad, f'production classifyAbc vs reference on the pareto fixture: {len(bad)} differences, e.g. {bad[:3]}')
    return rows, prod


def bad_geometry(rig):
    bad = []
    for cls, style in rig.styles():
        if 'NaN' in style or 'Infinity' in style:
            bad.append(style)
        for part in style.split(';'):
            part = part.strip()
            for prop in ('width:', 'left:', 'flex-basis:'):
                if part.startswith(prop) and part[len(prop):].strip().startswith('-'):
                    bad.append(f'{cls} {part}')
    return bad


def baseline_same(rig, fixture_name, theme, vp, overlay):
    fx = render.load_fixtures()[fixture_name]
    name = f'{fixture_name}__{theme}__{vp}'
    out = render.OUT_ROOT / 'abc-tests'
    r = render.render_case(rig.browser, rig.bundle, name, fx, theme, vp, overlay, out, png=False, dom_out=True)
    base = (HERE / 'baselines' / 'dom' / f'{name}.txt').read_text()
    now = (out / 'dom' / f'{name}.txt').read_text()
    if now == base:
        return True, r
    # fix round 8: a legacy case may differ from the baseline only by the owner-approved named classes
    # (copy_classes.py: NO_GROUPING_COMMA / SIGNIFICANT_DIGITS text pairs, AUTHOR_COLOUR); the baseline is never re-taken
    from copy_classes import legacy_classes
    named = legacy_classes(name, base, now)
    if named:
        NAMED_BASELINE[name] = '+'.join(named)
    return bool(named), r


NAMED_BASELINE = {}


# ─── B: base cases (scope section 3) ────────────────────────────────

LEGACY_VIEWS = [('light', 'narrow'), ('dark', 'wide'), ('hc', 'wide')]


@case('B01', 'old report without new objects renders identically (segments, Total, styled, Codex dark)')
def b01(rig):
    n = 0
    for fx in ('three-seg', 'total-bound', 'styled-a', 'codex-dark'):
        for theme, vp in LEGACY_VIEWS:
            same, r = baseline_same(rig, fx, theme, vp, {})
            check(same, f'{fx} {theme} {vp} DOM differs from the main baseline')
            check(not r.get('exception') and not r['pageErrors'], f'{fx} {r}')
            n += 1
    named = {k: v for k, v in NAMED_BASELINE.items() if k.split('__')[0] in ('three-seg', 'total-bound', 'styled-a', 'codex-dark')}
    return f'{n}/{n} DOM identical to baseline or named classes only {sorted(named.items())} (no displayMode object)'


@case('B02', 'explicit/invalid mode falls back to Time breakdown; ABC->Time breakdown switch leaks nothing')
def b02(rig):
    for mode in ('timeBreakdown', 'bogus'):
        same, _ = baseline_same(rig, 'three-seg', 'light', 'narrow', {'displayMode': {'mode': mode}})
        check(same, f'mode {mode} differs from baseline')
    fx = render.load_fixtures()['three-seg']
    rig.mount(fx['rows'], render.deep_merge(fx.get('objects', {}), abc_objects('rows')))
    p = rig.update(objects=render.deep_merge(fx.get('objects', {}), {'displayMode': {'mode': 'timeBreakdown'}}))
    healthy(p)
    check(p['bodies'] == 0 and not p['abcMode'], f'ABC leaked after switch: bodies {p["bodies"]}')
    check(p['progressRows'] == len(fx['rows']), f'time breakdown rows {p["progressRows"]} != {len(fx["rows"])}')
    check(not p['marks'], 'ABC marks remain after switch')
    sr = rig.page.evaluate("document.querySelectorAll('.tb-abc-sr').length")
    check(sr == 0, f'{sr} ABC descriptions left after switch')
    switched = rig.page.evaluate('tbSerialize()')
    rig.mount(fx['rows'], render.deep_merge(fx.get('objects', {}), {'displayMode': {'mode': 'timeBreakdown'}}))
    fresh = rig.page.evaluate('tbSerialize()')
    check(switched == fresh, 'Time breakdown after an ABC frame differs from a fresh Time breakdown mount')
    d = rig.descriptors()
    check(d['error'] is None and not any(f['object'] == 'abcSettings' for f in d['found']), 'ABC card visible in Time breakdown mode')
    return 'timeBreakdown + bogus identical to baseline; ABC->Time breakdown DOM == fresh mount; ABC card hidden'


@case('B03', 'Time breakdown category-less, Sort Order, Total-only and duplicate-segment paths unchanged')
def b03(rig):
    n = 0
    for fx in ('nocat', 'sort-order', 'total-only', 'dup-seg', 'extreme'):
        for theme, vp in LEGACY_VIEWS:
            same, _ = baseline_same(rig, fx, theme, vp, {'displayMode': {'mode': 'timeBreakdown'}})
            check(same, f'{fx} {theme} {vp} differs')
            n += 1
    named = {k: v for k, v in NAMED_BASELINE.items() if k.split('__')[0] in ('nocat', 'sort-order', 'total-only', 'dup-seg', 'extreme')}
    return f'{n}/{n} DOM identical to baseline or named classes only {sorted(named.items())}'


BATTERY = [None, '@@undef', '', ' ', 'abc', '@@false', 0, -5, '12', 42, '@@Inf', '@@NaN', '@@true']


def tb_cat(columns):
    """A categorical DataView for bindAbc: columns = [(role, values, displayName)]."""
    n = len(columns[0][1])
    return {'categories': [{'source': {'roles': {'category': True}}, 'values': [f'r{i}' for i in range(n)]}],
            'values': [{'source': {'roles': {role: True}, 'format': '#,0', 'displayName': name}, 'values': vals} for role, vals, name in columns]}


@case('B04', '1180.2.4 battery in both modes, Total and segment-sum: excluded, never coerced to 0')
def b04(rig):
    for fx in ('battery-seg', 'battery-total'):
        for theme, vp in LEGACY_VIEWS:
            same, _ = baseline_same(rig, fx, theme, vp, {'displayMode': {'mode': 'timeBreakdown'}})
            check(same, f'time breakdown {fx} differs')
    # Total bound: the Total reading ranks
    b = pure([{'fn': 'bindAbc', 'args': [tb_cat([('totalValue', BATTERY, 'Avg Total Time')])]}])[0]
    # fix round 4 (item 2): a binding without rows is an assertion failure, not a KeyError in the checker
    check(isinstance(b, dict) and 'rows' in b, f'bindAbc (Total) returned no rows: {str(b)[:200]}')
    got = [(r['label'], r['value']) for r in b['rows']]
    check(got == [('r6', 0), ('r7', -5), ('r8', 12), ('r9', 42)], f'bindAbc (Total) kept {got}')
    check(b['excluded'] == 9 and b['received'] == 13 and b['source'] == 'total' and b['measureName'] == 'Avg Total Time', f"Total binding {b}")
    # No Total: a row with ANY non-numeric bound segment is excluded, never summed as 0
    ones = [1] * len(BATTERY)
    b = pure([{'fn': 'bindAbc', 'args': [tb_cat([('segment1', ones, 'Dispatch'), ('segment2', BATTERY, 'Travel')])]}])[0]
    check(isinstance(b, dict) and 'rows' in b, f'bindAbc (segments) returned no rows: {str(b)[:200]}')
    got = [(r['label'], r['value']) for r in b['rows']]
    # fix round 2 (ruling 2026-11-17 s2): the -5 segment is a NEGATIVE category (rejects the calculation), not a row
    check(got == [('r6', 1), ('r8', 13), ('r9', 43)], f'bindAbc (segments) kept {got}')
    check(b['excluded'] == 9 and b['negative'] == 1 and b['negativeRoles'] == ['segment2'] and b['source'] == 'segments'
          and b['measureName'] == 'Dispatch + Travel', f"segment binding {b}")
    rows = [{'category': f'r{i}', 'total': v} for i, v in enumerate(BATTERY)]
    p = rig.mount(rows, abc_objects('split'))
    healthy(p)
    check(p['state'] == STR['Abc_State_NegativeOne'].replace('{0}', 'Avg Total Time'), f'state {p["state"]}')
    want = STR['Abc_Notice_Excluded'].replace('{0}', '9').replace('{1}', 'Avg Total Time')
    check(want in p['notices'], f'notices {p["notices"]}')
    rows2 = [dict(r, total=(None if r['total'] == -5 else r['total'])) for r in rows]
    p = rig.mount(rows2, abc_objects('rows', abcSettings={'rowLimit': 10}))
    healthy(p)
    labels = sorted((mark_name(m), mark_class(m)) for m in p['marks'])
    check(labels == [('r6', 'C'), ('r8', 'A'), ('r9', 'A')], f'ABC battery marks {labels}')
    check(STR['Abc_Notice_Excluded'].replace('{0}', '10').replace('{1}', 'Avg Total Time') in p['notices'], f'notices {p["notices"]}')
    # segment-sum battery rendered: s1 = 1 everywhere, s2 = battery (the -5 row removed)
    rows3 = [{'category': f'r{i}', 's1': 1, 's2': (None if v == -5 else v)} for i, v in enumerate(BATTERY)]
    p = rig.mount(rows3, abc_objects('rows', abcSettings={'rowLimit': 10}))
    healthy(p)
    labels = sorted((mark_name(m), mark_class(m)) for m in p['marks'])
    check(labels == [('r6', 'C'), ('r8', 'A'), ('r9', 'A')], f'ABC segment battery marks {labels}')
    check(STR['Abc_Notice_ExcludedSegments'].replace('{0}', '10').replace('{1}', 'Avg Dispatch, Avg Travel') in p['notices'], f'segment notices {p["notices"]}')
    return 'time breakdown battery identical; bindAbc Total keeps r6=0 r7=-5 r8=12 r9=42 (excluded 9), segments keep 1/13/43 (excluded 9, r7 negative in segment2); ABC states and notices name the measure'


@case('B05', 'Total ranks in every style; segments and Sort Order beside it change no class; segment sum without Total ranks the same')
def b05(rig):
    rows, model = pareto_expected()
    expect = {c: keys(m) for c, m in members(model).items()}
    for style in ('split', 'rows', 'twin'):
        for fields, data in (('total', rows), ('total+segments+sort', with_tb_fields(rows)), ('segments-only', segment_rows(rows))):
            p = rig.mount(data, abc_objects(style, abcSettings={'rowLimit': 40}))
            healthy(p)
            check(p['style'] == style, f'{style} {fields}: style {p["style"]} state {p["state"]}')
            by, _ = selections_by_class(rig, p)
            for c in 'ABC':
                union = sorted(set(k for sel in by[c] for k in sel))
                check(union == expect[c], f'{style} {fields}: class {c} selects {len(union)} keys, expected {len(expect[c])}')
    return f'3 styles x (Total, Total+segments+Sort Order, segments only) -> A {len(expect["A"])} B {len(expect["B"])} C {len(expect["C"])} keys each'


@case('B06', 'missing Category/measure, duplicate Total or segment, second Category give explicit states')
def b06(rig):
    cases = {
        'noCategory': ([{'total': 5}, {'total': 3}], 'Abc_State_NoCategory', None),
        'noMeasure': ([{'category': 'a', 'sortOrder': 5}], 'Abc_State_NoMeasure', None),
        'multiTotal': ([{'category': 'a', 'total': 10, 'total2': 99}, {'category': 'b', 'total': 20, 'total2': 88}], 'Abc_State_MultiMeasure', 'Abc_Role_totalValue'),
        'multiSegment': ([{'category': 'a', 's1': 10, 's1b': 99}, {'category': 'b', 's1': 20, 's1b': 88}], 'Abc_State_MultiMeasure', 'Abc_Role_segment1'),
        'multiCategory': ([{'category': 'a', 'category2': 'x', 'total': 1}], 'Abc_State_MultiCategory', None),
    }
    for name, (rows, key, role) in cases.items():
        want = STR[key].replace('{0}', STR[role]) if role else STR[key]
        for style in ('split', 'rows', 'twin'):
            p = rig.mount(rows, abc_objects(style))
            healthy(p)
            check(p['state'] == want, f'{name}/{style}: state {p["state"]}')
            check(not p['marks'] and p['bodies'] == 0, f'{name}/{style}: drew marks from an ambiguous binding')
    # a duplicate SEGMENT beside a single Total is not ambiguous: the Total ranks
    p = rig.mount([{'category': 'a', 'total': 10, 's1': 1, 's1b': 2}, {'category': 'b', 'total': 20, 's1': 3, 's1b': 4}], abc_objects('split'))
    healthy(p)
    check(p['state'] is None and p['bodies'] == 1, f'Total + duplicate segment: state {p["state"]}')
    return '5 binding states x 3 styles each show their own message, no marks; duplicate segment beside a Total still classes'


@case('B07', '[80,15,5]: one item each, item shares 1/3, value shares 80/15/5')
def b07(rig):
    for rule in ('before', 'after'):
        m = classify([80, 15, 5], rule=rule)
        check(members(m) == {'A': [0], 'B': [1], 'C': [2]}, f'{rule}: {members(m)}')
        for c, v in zip('ABC', (0.80, 0.15, 0.05)):
            check(close(m['classes'][c]['itemShare'], 1 / 3), f'{rule} {c} itemShare {m["classes"][c]["itemShare"]}')
            check(close(m['classes'][c]['valueShare'], v), f'{rule} {c} valueShare {m["classes"][c]["valueShare"]}')
    return 'before and after: A={r0} B={r1} C={r2}; item 1/3 each; value .80/.15/.05'


@case('B08', '[90,10] under before: A=90, B=10, C empty and valid')
def b08(rig):
    m = classify([90, 10])
    check(members(m) == {'A': [0], 'B': [1], 'C': []}, f'{members(m)}')
    c = m['classes']['C']
    check(c['count'] == 0 and c['concentration'] is None and c['valueShare'] == 0, f'C {c}')
    p = rig.mount([{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}], abc_objects('twin'))
    healthy(p)
    check(STR['Abc_Unavailable'] in p['text'], 'empty C does not say n/a')
    return 'A={90} B={10} C={} with concentration null; twin shows "n/a" for C'


@case('B09', 'ties: deterministic classes across reordering; equal labels with distinct identities kept apart')
def b09(rig):
    labels = ['d', 'b', 'a', 'c', 'e', 'f']
    values = [10, 10, 10, 10, 5, 5]
    seen = set()
    for perm in ([0, 1, 2, 3, 4, 5], [5, 4, 3, 2, 1, 0], [2, 4, 0, 5, 1, 3]):
        m = classify([values[k] for k in perm], [labels[k] for k in perm])
        by_label = tuple(sorted((r['label'], r['cls']) for r in m['rows']))
        seen.add(by_label)
    check(len(seen) == 1, f'{len(seen)} different memberships across orderings')
    m = classify([7, 7, 7], ['Same', 'Same', 'Other'])
    check(m['itemCount'] == 3 and sorted(r['index'] for r in m['rows']) == [0, 1, 2], f'collapsed: {m["rows"]}')
    p = rig.mount([{'category': 'Same', 'total': 7}, {'category': 'Same', 'total': 7}, {'category': 'Other', 'total': 7}], abc_objects('rows'))
    healthy(p)
    item_keys = sorted(k for i, mk in enumerate(p['marks']) for k in rig.act(i)['select'][0]['keys'])
    check(item_keys == ['cat:0', 'cat:1', 'cat:2'], f'rendered identities {item_keys}')
    return f'3 orderings -> 1 membership {dict(next(iter(seen)))}; duplicate labels keep cat:0 and cat:1'


@case('B10', 'zero-valued items count as items in C; all-zero total is an explicit state')
def b10(rig):
    m = classify([10, 0, 0])
    check(m['itemCount'] == 3 and members(m)['C'] == [1, 2], f'{members(m)}')
    check(close(m['classes']['C']['itemShare'], 2 / 3) and m['classes']['C']['concentration'] == 0, f"C {m['classes']['C']}")
    z = classify([0, 0, 0])
    check(z == {'status': 'noPositiveTotal', 'itemCount': 3, 'excluded': 0}, f'{z}')
    p = rig.mount([{'category': c, 'total': 0} for c in 'xyz'], abc_objects('split'))
    healthy(p)
    check(p['state'] == STR['Abc_State_NoPositiveTotal'].replace('{0}', '3'), f'state {p["state"]}')
    p = rig.mount([{'category': 'x', 'total': 0}], abc_objects('split'))
    check(p['state'] == STR['Abc_State_NoPositiveTotalOne'], f'state {p["state"]}')
    return 'zeros -> C with item share 2/3 and multiple 0; all-zero -> noPositiveTotal (3) and the single-item wording'


@case('B11', 'negative/nonfinite totals and extreme finite operands: no Infinity, no negative width, no fake zero')
def b11(rig):
    n = classify([5, -2, -1])
    check(n['status'] == 'negative' and n['negatives'] == 2, f'{n}')
    m = classify(['@@MAX', '@@MAX', 1])
    check(m['status'] == 'ok' and m['valueTotal'] is None and m['classes']['A']['valueSum'] is None, f"totals {m['valueTotal']} {m['classes']['A']['valueSum']}")
    shares = [r['share'] for r in m['rows']]
    check(all(isinstance(s, (int, float)) for s in shares) and close(sum(shares), 1), f'shares {shares}')
    for style in ('split', 'rows', 'twin'):
        p = rig.mount([{'category': 'a', 'total': '@@MAX'}, {'category': 'b', 'total': '@@MAX'}, {'category': 'c', 'total': 1}], abc_objects(style))
        healthy(p)
        check('NaN' not in p['text'] and 'Infinity' not in p['text'], f'{style}: NaN/Infinity in text')
        if style != 'rows':  # rows shows per-item values and shares, no grand total
            check(STR['Abc_ValueTooLarge'] in p['text'], f'{style}: overflowing total not stated')
        check(not bad_geometry(rig), f'{style}: {bad_geometry(rig)[:3]}')
    return 'negatives rejected (2); MAX_VALUE x2 -> shares sum 1, totals null -> "too large to total" (split, twin), no NaN/Infinity/bad geometry in all 3 styles'


@case('B12', 'threshold validation, exact-cutoff behaviour, mode persistence')
def b12(rig):
    grid = [((80, 95), True), ((0, 95), False), ((80, 80), False), ((95, 80), False), ((80, 100), False),
            (('@@NaN', 95), False), ((0.5, 99.5), True)]
    res = pure([{'fn': 'checkAbcSettings', 'args': [{'aCut': a, 'bCut': b, 'rule': 'before', 'rowLimit': 6}]} for (a, b), _ in grid])
    for ((a, b), ok), r in zip(grid, res):
        check(r['ok'] == ok and (ok or r['problem'] == 'cutoffs'), f'{a},{b} -> {r}')
    rl = pure([{'fn': 'checkAbcSettings', 'args': [{'aCut': 80, 'bCut': 95, 'rule': 'before', 'rowLimit': v}]} for v in (0, 1, 2.5, 500, 501, 30000)])
    check([r['ok'] for r in rl] == [False, True, False, True, False, False], f'rowLimit {[r["ok"] for r in rl]}')
    # exact cutoff: running share reaches exactly 80 at the second item
    check(members(classify([80, 15, 5], rule='after'))['A'] == [0], 'after: 80 == aCut is not A')
    check(members(classify([80, 15, 5], rule='before'))['B'] == [1], 'before: item starting at 80 is not B')
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('split', abcSettings={'aCut': 0}))
    check(p['state'] == STR['Abc_State_Cutoffs'], f'bad cutoffs state {p["state"]}')
    p = rig.mount(rows, abc_objects('split', abcSettings={'rowLimit': 0}))
    check(p['style'] == 'split' and p['state'] is None, 'invalid rowLimit blanked the split style')
    p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': 0}))
    items0 = sum(1 for m in p['marks'] if (m.get('data') or {}).get('abcKind') == 'item')
    check(p['state'] is None and p['style'] == 'rows' and items0 == 1, f'rows rowLimit 0 should clamp to 1 row: state {p["state"]}, {items0} rows')
    objs = abc_objects('twin', abcSettings={'aCut': 70, 'bCut': 90})
    p = rig.mount(rows, objs)
    d = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}
    check(d.get(('abcSettings', 'aCut')) == 70 and d.get(('abcSettings', 'bCut')) == 90, f'descriptors {d.get(("abcSettings", "aCut"))}')
    p = rig.update(objects=render.deep_merge(objs, {'displayMode': {'mode': 'timeBreakdown'}}))
    p = rig.update(objects=objs)
    d = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}
    check(d.get(('abcSettings', 'aCut')) == 70 and p['style'] == 'twin' and p['persist'] == 0, 'settings did not survive the round trip')
    return f'{len(grid)} cutoff pairs + 6 rowLimits (0,1,2.5,500,501,30000) validated; exact 80 handled per rule; aCut 70/bCut 90 survive abc->timeBreakdown->abc with 0 persist calls; a saved rowLimit 0 renders clamped to 1'


@case('B13', 'both bars conserve shares and counts; display rounding never invents 100%')
def b13(rig):
    rows, m = pareto_expected()
    cl = m['classes']
    check(sum(cl[c]['count'] for c in 'ABC') == m['itemCount'] == len(rows), 'counts do not add up')
    check(close(sum(cl[c]['itemShare'] for c in 'ABC'), 1, 1e-12) and close(sum(cl[c]['valueShare'] for c in 'ABC'), 1, 1e-12), 'shares do not add to 1')
    fmt = pure([{'fn': 'pct', 'args': [v]} for v in (0.99996, 0.0000004, 1, 0, 0.5, -0.1)])
    # fix round 5 (item 2): a share that would read 100.0 reads as the bound it is (">99.9%"), not a measured 99.9
    check(fmt == ['>99.9%', '<0.1%', '100%', '0%', '50.0%', '0%'], f'pct {fmt}')
    p = rig.mount(rows, abc_objects('split'), vp='wide')
    healthy(p)
    import re
    bases = [float(x) for x in rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-seg')).map(e => parseFloat(e.style.flexBasis))")]
    # the style attribute keeps ~6 significant digits (82.3805%), so the sum is exact to 1e-3, not 1e-9
    check(len(bases) == 6 and close(sum(bases[:3]), 100, 1e-3) and close(sum(bases[3:]), 100, 1e-3), f'segment bases {bases}')
    return f'counts {[cl[c]["count"] for c in "ABC"]} sum {m["itemCount"]}; both split bars sum to 100% (6 segments); pct(0.99996)=>99.9%, pct(4e-7)=<0.1%'


@case('B14', 'class click/Ctrl/Meta/keyboard select member arrays; context menu and tooltip data')
def b14(rig):
    rows, m = pareto_expected()
    p = rig.mount(rows, abc_objects('split'), vp='wide')
    expect = {c: keys(v) for c, v in members(m).items()}
    seg = next(i for i, mk in enumerate(p['marks']) if 'tb-abc-seg' in mk['cls'] and mark_class(mk) == 'B')
    plain = rig.act(seg)['select'][0]
    check(plain['isArray'] and not plain['multi'] and sorted(plain['keys']) == expect['B'], f'plain {plain}')
    for mod in ('ctrl', 'meta'):
        s = rig.act(seg, **{mod: True})['select'][0]
        check(s['multi'] and sorted(s['keys']) == expect['B'], f'{mod} {s}')
    for key in ('Enter', ' '):
        s = rig.act(seg, 'key', key=key)['select'][0]
        check(sorted(s['keys']) == expect['B'] and not s['multi'], f'key {key!r} {s}')
    s = rig.act(seg, 'key', key='Enter', ctrl=True)['select'][0]
    check(s['multi'], 'Ctrl+Enter is not additive')
    menu = rig.act(seg, 'contextmenu')['menu']
    check(len(menu) == 1 and menu[0]['empty'], f'group context menu {menu}')
    menu = rig.act(seg, 'key', key='F10', shift=True)['menu']
    check(len(menu) == 1 and menu[0]['empty'], f'Shift+F10 {menu}')
    tip = rig.act(seg, 'mousemove')['tip']
    check(len(tip) == 1 and tip[0]['keys'] == [] and dict(tip[0]['items']).get('Class') == 'B', f'group tooltip {tip}')
    # fix round 1 (F10): one tab stop per class (the legend items); the bar segments keep click,
    # keys, menu and tooltip as pointer-only duplicates (no tab stop, hidden from assistive tech)
    stops = [mk for mk in p['marks'] if mk['tab'] == 0]
    check(len(stops) == 3 and all(mk['role'] == 'button' and 'tb-abc-legend-item' in mk['cls'] for mk in stops), f'tab stops {stops}')
    check(all(mk['tab'] < 0 for mk in p['marks'] if 'tb-abc-seg' in mk['cls']), 'a bar segment is a tab stop')
    p = rig.mount(rows, abc_objects('rows'))
    item = next(i for i, mk in enumerate(p['marks']) if 'tb-abc-row-fold' not in mk['cls'])
    first = m['rows'][0]['index']
    check(rig.act(item)['select'][0]['keys'] == [f'cat:{first}'], 'item row does not select its own identity')
    menu = rig.act(item, 'contextmenu')['menu']
    check([{k: m[k] for k in ('keys', 'empty')} for m in menu] == [{'keys': [f'cat:{first}'], 'empty': False}], f'item context menu {menu}')
    tip = rig.act(item, 'mousemove')['tip']
    check(tip[0]['keys'] == [f'cat:{first}'], f'item tooltip identities {tip[0]["keys"]}')
    p = rig.mount(rows, abc_objects('rows'), constantIdentity=True)
    neg = sorted(set(k for i in range(len(p['marks'])) for k in rig.act(i)['select'][0]['keys']))
    check(neg == ['row0'], f'negative control: constant identity gave {neg}')
    return f'B segment selects {len(expect["B"])} ids (array), Ctrl/Meta/Ctrl+Enter additive, Enter/Space select, group menu = root, item menu/tooltip = own id; constant-identity negative control collapses to row0'


@case('B15', 'HC, dark/light/Neon, custom colours and non-colour cues')
def b15(rig):
    rows = pareto_rows()
    fills = {}
    for theme in ('light', 'dark'):
        rig.mount(rows, abc_objects('split'), theme=theme)
        fills[theme] = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-seg')).slice(0,3).map(e => getComputedStyle(e).backgroundColor)")
        check(len(set(fills[theme])) == 3, f'{theme}: classes share a colour {fills[theme]}')
    check(fills['light'] != fills['dark'], 'light and dark use the same fills')
    p = rig.mount(rows, abc_objects('split'), theme='hc')
    healthy(p)
    hc = rig.page.evaluate("""() => ({
        letters: Array.from(document.querySelectorAll('.tb-abc-chip-letter')).map(e => e.textContent),
        patterns: Array.from(document.querySelectorAll('.tb-abc-seg')).map(e => e.style.backgroundImage),
        colours: Array.from(new Set(Array.from(document.querySelectorAll('.tb-abc *')).flatMap(e => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor]).filter(c => c !== 'rgba(0, 0, 0, 0)')))
    })""")
    check({'A', 'B', 'C'} <= set(hc['letters']), f'HC letters {hc["letters"]}')
    check(sum(1 for x in hc['patterns'] if 'repeating-linear-gradient' in x) == 2, f'HC B hatch missing {hc["patterns"]}')
    check(set(hc['colours']) <= {'rgb(255, 255, 255)', 'rgb(0, 0, 0)'}, f'HC uses non-system colours {hc["colours"]}')
    rig.mount(rows, abc_objects('twin', abcSettings={'aColor': {'solid': {'color': '#6b4fbb'}}}), theme='light')
    custom = rig.page.evaluate("() => getComputedStyle(document.querySelector('.tb-abc-twin-fill')).backgroundColor")
    check(custom == 'rgb(107, 79, 187)', f'A override not applied: {custom}')
    p = rig.mount(rows, abc_objects('twin', codexTheme={'mode': 'neon'}), theme='dark')
    healthy(p)
    return f'light/dark distinct 3-class fills; HC letters A/B/C, B hatched (2 segments), only fg/bg colours; A override #6b4fbb applied; Neon renders healthy'


@case('B16', 'small viewports, long captions, large fonts, empty classes, tiny segments: no overlap or bad geometry')
def b16(rig):
    rows = pareto_rows()
    long_rows = [dict(r, category=r['category'] + ' — Regional Distribution Partner Network') for r in rows]
    tiny = [{'category': f'c{i}', 'total': (100000 if i == 0 else 1)} for i in range(30)]
    n = 0
    for style in ('split', 'rows', 'twin'):
        for data, extra in ((long_rows, {'timeBreakdownStyle': {'categoryFontSize': 18}}), (tiny, {}), ([{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}], {})):
            for vp in ((240, 320), 'narrow'):
                p = rig.mount(data, render.deep_merge(abc_objects(style), extra), vp=vp)
                healthy(p)
                t = rig.text_bounds()
                check(not t['problems'], f'{style} {vp}: {t["problems"][:3]}')
                o = rig.overlap()
                check(not o['problems'], f'{style} {vp}: {o["problems"][:3]}')
                check(not bad_geometry(rig), f'{style} {vp}: {bad_geometry(rig)[:3]}')
                n += 1
    return f'{n} layouts (incl. 240x320, font 18, tiny tail, empty C), each with a visible body: 0 overlap/clip/truncation/broken-word problems'


@case('B17', 'no data, filtered-to-empty, repeated updates, resize, destroy: events and formatting model stay valid')
def b17(rig):
    # With no DataView there are no saved objects either, so the mode is unknowable and the
    # visual shows the Time breakdown empty state (displayMode lives in the DataView metadata).
    p = rig.mount([], abc_objects('split'), noDataView=True)
    healthy(p)
    empty = rig.page.evaluate("document.querySelectorAll('.time-breakdown-empty').length")
    check(empty == 1 and p['bodies'] == 0, f'no dataView: time-breakdown-empty {empty} bodies {p["bodies"]}')
    p = rig.mount([{'category': 'a', 'total': None}, {'category': 'b', 'total': ''}], abc_objects('split'))
    healthy(p)
    check(p['state'] == STR['Abc_State_Empty'].replace('{0}', 'Avg Total Time') and STR['Abc_Notice_Excluded'].replace('{0}', '2').replace('{1}', 'Avg Total Time') in p['notices'], f'filtered state {p["state"]} {p["notices"]}')
    rows = pareto_rows()
    rig.mount(rows, abc_objects('rows'))
    for w, h in ((300, 400), (900, 500), (360, 520)):
        p = rig.update(width=w, height=h)
    p = rig.update(rows=rows[:10])
    healthy(p)
    check(p['bodies'] == 1, f'{p["bodies"]} ABC bodies after repeated updates')
    d = rig.descriptors()
    check(d['error'] is None and d['found'], f'formatting model {d["error"]}')
    before = p['started']
    rig.page.evaluate('TBH.instances.host.visual.destroy()')
    rig.page.evaluate('TBH.updateVisual("host", {})')
    after = rig.probe()
    check(after['started'] == before and not after['pageErrors'], f'update after destroy started {after["started"]} (was {before}) errors {after["pageErrors"]}')
    return f'no-data and filtered-to-empty states; 4 updates -> 1 body, events balanced ({p["started"]}/{p["finished"]}); update after destroy is a no-op'


@case('B18', '0/1/1,000/30,000 categories, incompleteness marker, exactly-cap: warnings and bounded rendering')
def b18(rig):
    def rows_n(n):
        return [{'category': f'item {i:05d}', 'total': (n - i) * 3 + 1} for i in range(n)]
    out = []
    p = rig.mount([], abc_objects('rows'))
    healthy(p)
    check(p['state'] == STR['Abc_State_NoCategory'], f'0 rows: {p["state"]}')
    p = rig.mount(rows_n(1), abc_objects('rows'))
    healthy(p)
    check(len(p['marks']) == 1 and not p['notices'], f'1 row: {len(p["marks"])} marks {p["notices"]}')
    p = rig.mount(rows_n(1000), abc_objects('rows'))
    healthy(p)
    check(not p['notices'], f'1000 rows notices {p["notices"]}')
    out.append(f'1000: {rig.mount_ms:.0f} ms')
    p = rig.mount(rows_n(30000), abc_objects('rows'))
    healthy(p)
    unverified = STR['Abc_Notice_Unverified'].replace('{0}', '30,000').replace('{1}', '30,000')
    check(p['notices'] == [unverified], f'30000 notices {p["notices"]}')
    big = rows_n(30000)
    want = fold_view(ref_model(big), 6)
    want_items = sum(1 for e in want if e['kind'] == 'item')
    want_folds = sum(1 for e in want if e['kind'] == 'fold')
    check(want_items == 6 and want_folds >= 1, f'fixture precondition: view has {want_items} items, {want_folds} folds')
    kinds = [(m.get('data') or {}).get('abcKind') or ('fold' if 'tb-abc-row-fold' in m['cls'] else 'item') for m in p['marks']]
    check(kinds.count('item') == want_items and kinds.count('fold') == want_folds, f'30000 rows drew {kinds.count("item")} items + {kinds.count("fold")} folds, expected {want_items} + {want_folds}')
    rows_dom = rig.page.evaluate("document.querySelectorAll('.tb-abc-row').length")
    check(rows_dom == want_items + want_folds + 1, f'{rows_dom} row nodes for 30000 categories (expected {want_items + want_folds} + header)')
    # Fix round 2: the 5,000 ms budget (set in 4493332, no recorded basis) applies to the visual's own
    # update() calls; mount_ms also carries the harness shipping 30,000 rows over the Playwright channel,
    # which measured ~4 s of a 4.4 s mount at load ~50. The load-independent gate is fix2 G05.
    check(update_total(rig, '30000 rows') < 5000, f'30000 rows: visual.update {rig.update_ms} ms (mount {rig.mount_ms:.0f} ms)')
    out.append(f'30000: {rig.mount_ms:.0f} ms (visual.update {rig.update_ms} ms), exactly {want_items} items + {want_folds} folds ({rows_dom} row nodes incl. header)')
    p = rig.mount(rows_n(29999), abc_objects('rows'))
    check(not p['notices'], f'29999 notices {p["notices"]}')
    p = rig.mount(rows_n(50), abc_objects('split'), segment=True)
    check(p['notices'] == [STR['Abc_Notice_Partial']], f'segment notices {p["notices"]}')
    comp = pure([{'fn': 'completenessOf', 'args': a} for a in ([True, 5], [False, 30000], [False, 29999], [False, 30001])])
    check(comp == ['partial', 'unverified', 'complete', 'unverified'], f'completenessOf {comp}')
    return '; '.join(out) + '; 30000 -> unverified notice, 29999 -> none, segment -> partial'


# ─── S: style / folding cases (scope section 9) ─────────────────────

@case('S01', 'style/row-limit/boundary defaults and invalid metadata')
def s01(rig):
    rows = pareto_rows()
    p = rig.mount(rows, {'displayMode': {'mode': 'abc'}})
    healthy(p)
    d = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}
    check(('abcSettings', 'rowLimit') not in d, 'rowLimit shown for the split style')
    p = rig.mount(rows, {'displayMode': {'mode': 'abc'}, 'abcSettings': {'style': 'rows'}})
    rl = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}.get(('abcSettings', 'rowLimit'))
    got = (p['style'], d[('abcSettings', 'style')]['value'], d[('abcSettings', 'boundaryRule')]['value'], d[('abcSettings', 'aCut')], d[('abcSettings', 'bCut')], rl)
    p = rig.mount(rows, {'displayMode': {'mode': 'abc'}})
    check(got == ('rows', 'split', 'before', 80, 95, 6), f'defaults {got}')
    p = rig.mount(rows, {'displayMode': {'mode': 'abc'}, 'abcSettings': {'style': 'bogus', 'boundaryRule': 'sideways'}})
    healthy(p)
    d = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}
    check(p['style'] == 'split' and d[('abcSettings', 'style')]['value'] == 'split' and d[('abcSettings', 'boundaryRule')]['value'] == 'before', f'invalid metadata -> {p["style"]}')
    check(p['persist'] == 0, 'invalid metadata was rewritten into the report')
    p = rig.mount(rows, {})
    d = rig.descriptors()
    check(not any(f['object'] == 'abcSettings' for f in d['found']), 'ABC card shown in default (Time breakdown) mode')
    return f'defaults {got}; bogus style/rule -> split/before with 0 persist calls; ABC card hidden in Time breakdown'


@case('S02', 'style and mode round trips leave one body and no stale marks')
def s02(rig):
    rows = pareto_rows()
    rig.mount(rows, abc_objects('split'))
    seq = ['rows', 'twin', 'split', 'twin', 'rows']
    for style in seq:
        p = rig.update(objects=abc_objects(style))
        healthy(p)
        check(p['style'] == style and p['bodies'] == 1, f'{style}: style {p["style"]} bodies {p["bodies"]}')
    p = rig.update(objects={'displayMode': {'mode': 'timeBreakdown'}})
    check(p['bodies'] == 0 and not p['marks'], 'ABC left after switch to Time breakdown')
    p = rig.update(objects=abc_objects('twin'))
    healthy(p)
    check(p['style'] == 'twin' and len(p['marks']) == 3, f'twin marks {len(p["marks"])}')
    return f'{len(seq)} style switches + abc->timeBreakdown->abc: always 1 body, twin back with 3 marks'


@case('S03', 'same classes, totals and identities across styles; rowLimit changes none of them')
def s03(rig):
    rows, m = pareto_expected()
    expect = {c: keys(v) for c, v in members(m).items()}
    for style, limit in (('split', 6), ('twin', 6), ('rows', 1), ('rows', 6), ('rows', 40), ('split', 1)):
        p = rig.mount(rows, abc_objects(style, abcSettings={'rowLimit': limit}))
        healthy(p)
        by, _ = selections_by_class(rig, p)
        got = {c: sorted(set(k for sel in by[c] for k in sel)) for c in 'ABC'}
        check(got == expect, f'{style} N={limit}: membership differs')
    total = m['valueTotal']
    check(total == sum(r['total'] for r in rows), f'model total {total}')
    for style in ('split', 'twin'):
        p = rig.mount(rows, abc_objects(style))
        text = rig.page.evaluate("document.querySelector('.tb-abc').textContent")
        # fix round 8: the mock host's default measure format is '0', which has no grouping comma, so the total
        # prints without a thousands separator (owner ruling: grouping only where the format has a grouping comma)
        check(f'{total}' in text and f'{total:,}' not in text and f'{len(rows)} items' in text, f'{style}: totals {total} / {len(rows)} items not shown')
    return f'split/twin/rows at N=1,6,40 select identical A/B/C sets ({len(expect["A"])}/{len(expect["B"])}/{len(expect["C"])}); split and twin show {len(rows)} items and {total}'


@case('S04', 'before/after crossing: exact-cutoff [80,15,5] and overshoot [90,10]')
def s04(rig):
    check(members(classify([80, 15, 5], rule='before')) == {'A': [0], 'B': [1], 'C': [2]}, 'before [80,15,5]')
    check(members(classify([80, 15, 5], rule='after')) == {'A': [0], 'B': [1], 'C': [2]}, 'after [80,15,5]')
    check(members(classify([90, 10], rule='before')) == {'A': [0], 'B': [1], 'C': []}, 'before [90,10]')
    check(members(classify([90, 10], rule='after')) == {'A': [], 'B': [0], 'C': [1]}, 'after [90,10]')
    p = rig.mount([{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}], abc_objects('rows', abcSettings={'boundaryRule': 'after'}))
    healthy(p)
    labels = sorted((mark_name(mk), mark_class(mk)) for mk in p['marks'])
    check(labels == [('Big', 'B'), ('Small', 'C')], f'after rule rendered {labels}')
    return '[80,15,5] one each under both rules; [90,10] before A/B/-, after -/B/C (rendered: Big B, Small C)'


def fold_view(model, n):
    """PRODUCTION foldRows(model.rows, n), proven field by field against the reference fold (which
    recomputes sums, shares and cumulative start/end exactly from the values): kinds, item identities,
    and per fold the class, member identities, count, value sum, share, cumBefore and cumAfter
    (tolerances SHARE_TOL / VALUE_REL). Returns the production view, so the conservation and rendering
    checks that follow run on what production produced (Z1)."""
    want = ref.fold(model['rows'], n)
    prod = pure([{'fn': 'foldRows', 'args': [model['rows'], n]}])[0]
    def kinds(v):
        return [('item', e['row']['index']) if e['kind'] == 'item' else ('fold', e['fold']['cls']) for e in v]
    check(kinds(prod) == kinds(want), f'production foldRows(N={n}) view {kinds(prod)[-4:]} vs reference {kinds(want)[-4:]}')
    bad = []
    for p, w in zip(prod, want):
        if w['kind'] == 'fold':
            bad += diff_fields(f"N={n} fold {w['fold']['cls']}", p['fold'], w['fold'], exact=('cls', 'count', 'members'), values=('valueSum',), shares=('share', 'cumBefore', 'cumAfter'))
    check(not bad, f'production foldRows vs reference: {bad[:3]}')
    return prod


def fold_name(view, fold):
    """R2: "N more" only when the view shows an individual row of the fold's class; else "N items"."""
    shown = any(e['kind'] == 'item' and e['row']['cls'] == fold['cls'] for e in view)
    n = f"{fold['count']:,}"
    if shown:
        return STR['Abc_More'].replace('{0}', n)
    return STR['Abc_Item'] if fold['count'] == 1 else STR['Abc_Items'].replace('{0}', n)


@case('S05', 'rows N=1/6/at-count/above-count: no empty folds')
def s05(rig):
    rows, m = pareto_expected()
    # Z1: hard-coded view of the pareto fixture (40 rows classify A 8 / B 7 / C 25), independent of both
    # production and the reference: (individual rows, [(fold class, members)])
    literal = {1: (1, [('A', 7), ('B', 7), ('C', 25)]), 6: (6, [('A', 2), ('B', 7), ('C', 25)]), 40: (40, []), 50: (40, [])}
    out = []
    for n in (1, 6, 40, 50):
        v = fold_view(m, n)
        got = (sum(1 for e in v if e['kind'] == 'item'), [(e['fold']['cls'], e['fold']['count']) for e in v if e['kind'] == 'fold'])
        check(got == literal[n], f'N={n}: view {got}, fixture literal {literal[n]}')
        items = [e for e in v if e['kind'] == 'item']
        folds = [e['fold'] for e in v if e['kind'] == 'fold']
        check(len(items) == min(n, 40), f'N={n}: {len(items)} items')
        check(all(f['count'] > 0 for f in folds) and len(folds) <= 3, f'N={n}: folds {[f["count"] for f in folds]}')
        check(len(set(f['cls'] for f in folds)) == len(folds), f'N={n}: two folds of one class')
        check((len(folds) >= 1) if n < len(rows) else (len(folds) == 0), f'N={n}: precondition {len(folds)} folds for {len(rows)} rows')
        out.append(f'N={n}: {len(items)} items + folds {[(f["cls"], f["count"]) for f in folds]}')
        if n in (1, 40):
            # fix round 4 (item 1): Rows shows at most the author's Rows and fewer when the card is short
            # (the rest fold; fix4 H01/H02), so the full view is checked on a card tall enough for 40 rows
            p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': n}), vp=(360, 1600))
            healthy(p)
            check(len(p['marks']) == len(v), f'N={n}: rendered {len(p["marks"])} marks, view has {len(v)}')
    return '; '.join(out)


@case('S06', 'first N spans class boundaries in rank order; folds in A,B,C order')
def s06(rig):
    rows, m = pareto_expected()
    a = m['classes']['A']['count']
    n = a + 2
    v = fold_view(m, n)
    items = [e['row'] for e in v if e['kind'] == 'item']
    check([r['rank'] for r in items] == list(range(1, n + 1)), 'items not in rank order')
    check({r['cls'] for r in items} == {'A', 'B'}, f'N={n} items classes {[r["cls"] for r in items]}')
    folds = [e['fold']['cls'] for e in v if e['kind'] == 'fold']
    check(len(folds) >= 2, f'precondition: N={n} leaves {len(folds)} folds')
    check(folds == sorted(folds), f'fold order {folds}')
    tie = pure([{'fn': 'classifyAbc', 'args': [rows_of([5, 5, 5, 5, 1], ['e', 'a', 'd', 'b', 'z']), 0, DEFAULTS], 'keyOf': ['k3', 'k4', 'k1', 'k2', 'k0']}])[0]
    tv = fold_view(tie, 2)
    check([e['row']['label'] for e in tv if e['kind'] == 'item'] == ['d', 'b'], f"tie order {[e['row']['label'] for e in tv if e['kind'] == 'item']} is not by identity key")
    p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': n}))
    healthy(p)
    rendered = [(mark_name(mk), mark_class(mk)) for mk in p['marks'][:n]]
    check(rendered == [(r['label'], r['cls']) for r in items], 'rendered order differs from the ranked view')
    return f'N={n} ({a} A + 2 B) in rank order; folds {folds}; equal values ordered by identity key (d,b), not label; DOM matches'


@case('S07', 'fold count, value and member set conserve every row exactly once')
def s07(rig):
    rows, m = pareto_expected()
    for n in (1, 3, 6, 39):
        v = fold_view(m, n)
        seen = [e['row']['index'] for e in v if e['kind'] == 'item'] + [i for e in v if e['kind'] == 'fold' for i in e['fold']['members']]
        check(sorted(seen) == list(range(len(rows))) and len(seen) == len(set(seen)), f'N={n}: rows lost or duplicated')
        total = sum(e['row']['value'] if e['kind'] == 'item' else e['fold']['valueSum'] for e in v)
        check(total == m['valueTotal'], f'N={n}: value {total} != {m["valueTotal"]}')
        share = sum(e['row']['share'] if e['kind'] == 'item' else e['fold']['share'] for e in v)
        check(close(share, 1, 1e-12), f'N={n}: share {share}')
        for e in v:
            if e['kind'] == 'fold':
                check(e['fold']['count'] == len(e['fold']['members']), 'fold count != members')
    return f'N=1,3,6,39: all {len(rows)} rows once, value total {m["valueTotal"]}, shares sum 1'


@case('S08', 'cumulative intervals and cutoff lines; folding leaves the denominator unchanged')
def s08(rig):
    rows, m = pareto_expected()
    v = fold_view(m, 6)
    by_index = {r['index']: r for r in m['rows']}
    for e in v:
        if e['kind'] == 'fold':
            f = e['fold']
            check(f['cumBefore'] == by_index[f['members'][0]]['cumBefore'] and f['cumAfter'] == by_index[f['members'][-1]]['cumAfter'], f'fold {f["cls"]} interval')
    last = m['rows'][-1]
    check(last['cumAfter'] == 1, f'last cumAfter {last["cumAfter"]}')
    p = rig.mount(rows, abc_objects('rows', abcSettings={'aCut': 70, 'bCut': 90}))
    healthy(p)
    cuts = rig.page.evaluate("() => Array.from(new Set(Array.from(document.querySelectorAll('.tb-abc-cut, .tb-abc-cut-guide')).map(e => e.style.left || e.style.marginLeft)))")
    check(cuts == ['70%', '90%'], f'cut lines {cuts}')
    m2 = classify([r['total'] for r in rows], [r['category'] for r in rows], rowLimit=1)
    check(m2['valueTotal'] == m['valueTotal'] and members(m2) == members(m), 'rowLimit moved the denominator')
    return f'fold intervals = first/last member; last cumAfter 1; cut lines {cuts}; rowLimit 1 vs 6 same total {m["valueTotal"]}'


@case('S09', 'rows: individual vs folded selection, keyboard and context-menu targets, tooltips')
def s09(rig):
    rows, m = pareto_expected()
    v = fold_view(m, 6)
    p = rig.mount(rows, abc_objects('rows'))
    healthy(p)
    check(len(p['marks']) == len(v), 'marks != view rows')
    for i, (mk, e) in enumerate(zip(p['marks'], v)):
        sel = rig.act(i)['select'][0]
        kb = rig.act(i, 'key', key='Enter')['select'][0]
        menu = rig.act(i, 'contextmenu')['menu'][0]
        tip = rig.act(i, 'mousemove')['tip'][0]
        if e['kind'] == 'item':
            want = [f"cat:{e['row']['index']}"]
            check(sel['keys'] == want and kb['keys'] == want and menu['keys'] == want and tip['keys'] == want, f'item {mk["label"]}')
        else:
            # independent of foldRows: the class members not shown as individual rows
            shown = {x['row']['index'] for x in v if x['kind'] == 'item'}
            want = keys([i for i in m['classes'][e['fold']['cls']]['members'] if i not in shown])
            check(sorted(sel['keys']) == want and sorted(kb['keys']) == want, f'fold {mk["label"]} selects {len(sel["keys"])} of {len(want)}')
            check(menu['empty'] and tip['keys'] == [], f'fold menu/tooltip {menu} {tip["keys"]}')
            items = dict(tip['items'])
            check(items.get('Items') == str(e['fold']['count']) and items.get('Category') == fold_name(v, e['fold']), f'fold tooltip {items}')
            check(STR['Abc_Tip_Interval'] in items, 'fold tooltip lacks the running-share interval')
    return f'{sum(1 for e in v if e["kind"] == "item")} items select/menu/tooltip their own id; {sum(1 for e in v if e["kind"] == "fold")} folds select exactly their members (keyboard too), root menu, fold-name tooltip'


@case('S10', 'split and twin class selection equals the rows-style union for that class')
def s10(rig):
    rows, m = pareto_expected()
    got = {}
    for style in ('split', 'twin', 'rows'):
        p = rig.mount(rows, abc_objects(style))
        by, _ = selections_by_class(rig, p)
        if style == 'rows':
            got[style] = {c: sorted(set(k for sel in by[c] for k in sel)) for c in 'ABC'}
        else:
            for c in 'ABC':
                distinct = {tuple(s) for s in by[c]}
                check(len(distinct) == 1, f'{style} class {c}: marks disagree')
            got[style] = {c: list(next(iter({tuple(s) for s in by[c]}))) for c in 'ABC'}
    expect = {c: keys(v) for c, v in members(m).items()}
    check(all(expect[c] for c in 'ABC'), f'fixture precondition: a class is empty {[(c, len(expect[c])) for c in "ABC"]}')
    for style in ('split', 'twin', 'rows'):
        check(got[style] == expect, f'{style}: selections {[(c, len(got[style][c])) for c in "ABC"]} != fixture {[(c, len(expect[c])) for c in "ABC"]}')
    return f'split, twin and rows each select exactly the fixture-derived sets A {len(expect["A"])} / B {len(expect["B"])} / C {len(expect["C"])} keys'


@case('S11', 'twin concentration: empty class n/a, zero-valued class 0, rounding')
def s11(rig):
    m = classify([10, 0, 0])
    check(m['classes']['C']['concentration'] == 0, 'zero class concentration not 0')
    check(m['classes']['B']['concentration'] is None, 'empty class concentration not null')
    f = pure([{'fn': 'multiple', 'args': [x, 'n/a']} for x in (None, '@@Inf', 0, 0.995, 2.04, 1.0)])
    check(f == ['n/a', 'n/a', '0.00×', '0.99×', '2.0×', '1.0×'], f'multiple {f}')
    p = rig.mount([{'category': 'a', 'total': 10}, {'category': 'b', 'total': 0}, {'category': 'c', 'total': 0}], abc_objects('twin'))
    healthy(p)
    mults = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-twin-multiple')).map(e => e.textContent)")
    check(mults == ['3.0×', 'n/a', '0.00×'], f'rendered multiples {mults}')
    return f'multiples {f}; rendered A/B/C {mults}'


@case('S12', 'split tiny/empty segments: outside labels, no segment for an empty class, no negative widths')
def s12(rig):
    tiny = [{'category': f'c{i}', 'total': (100000 if i == 0 else 1)} for i in range(30)]
    p = rig.mount(tiny, abc_objects('split'))
    healthy(p)
    outside = rig.page.evaluate("document.querySelectorAll('.tb-abc-seg-out, .tb-abc-split-outside-item').length")
    check(outside >= 1, 'tiny segments have no outside label')
    check(not bad_geometry(rig), f'{bad_geometry(rig)[:3]}')
    p = rig.mount([{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}], abc_objects('split'))
    segs = [mark_class(mk) for mk in p['marks'] if 'tb-abc-seg' in mk['cls']]
    check(segs == ['A', 'B', 'A', 'B'], f'segments {segs}')
    return f'tiny tail -> {outside} outside labels, no bad geometry; [90,10] draws A,B segments only (no empty C)'


def rgb_set(colours):
    """CSS colours -> {(r, g, b)}, dropping fully transparent ones (alpha 0)."""
    out = set()
    for c in colours:
        nums = [float(x) for x in re.findall(r'[\d.]+', c)]
        if len(nums) >= 3 and not (len(nums) == 4 and nums[3] == 0):
            out.add(tuple(int(round(x)) for x in nums[:3]))
    return out


@case('S13', 'each style light/dark/HC with class colours that are not the zone/status colours')
def s13(rig):
    rows = pareto_rows()
    # Time breakdown segment fills (and legend swatches): every rect fill inside the row group.
    zone_js = """() => Array.from(document.querySelectorAll('svg.time-breakdown g rect:not(.time-breakdown-hit)')).map(e => e.getAttribute('fill')).filter(f => /^#[0-9a-f]{6}$/i.test(f)).map(f => 'rgb(' + [1, 3, 5].map(i => parseInt(f.slice(i, i + 2), 16)).join(',') + ')')"""
    fx = render.load_fixtures()['three-seg']
    rig.mount(fx['rows'], fx.get('objects', {}))
    status = rgb_set(rig.page.evaluate(zone_js))
    check(len(status) >= 2, f'could not read the segment colours: {status}')
    # Segment 1's default IS the theme accent token (#00d9ff), the hue the class ramp is built
    # from: on dark, class A is the full accent. That one shared token is reported, not
    # hidden (an open design question for review); every other segment colour must differ.
    accent = {(0, 217, 255)}
    shared_accent = status & accent
    status = status - accent
    n = 0
    for style in ('split', 'rows', 'twin'):
        for theme in ('light', 'dark', 'hc'):
            p = rig.mount(rows, abc_objects(style), theme=theme)
            healthy(p)
            check(p['style'] == style, f'{style} {theme}')
            fills = rgb_set(rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-seg, .tb-abc-own, .tb-abc-twin-track-value .tb-abc-twin-fill, .tb-abc-chip')).map(e => getComputedStyle(e).backgroundColor)"))
            check(fills and not (fills & status), f'{style} {theme} reuses a segment colour {fills & status}')
            n += 1
    return f'{n} style x theme renders healthy; class fills never equal the Time breakdown segment fills {sorted(status)}; shared accent token (dark class A = Segment 1 default) {sorted(shared_accent)}'


@case('S14', 'each style narrow/wide/large font with long names across repeated updates')
def s14(rig):
    rows = pareto_rows()
    long_rows = [dict(r, category=r['category'] + ' — Regional Distribution Partner Network') for r in rows]
    n = 0
    for style in ('split', 'rows', 'twin'):
        for vp in ('narrow', 'wide'):
            rig.mount(rows, abc_objects(style), vp=vp)
            p = rig.update(rows=long_rows, objects=abc_objects(style, timeBreakdownStyle={'categoryFontSize': 16}))
            p = rig.update(rows=long_rows)
            healthy(p)
            t = rig.text_bounds()
            check(not t['problems'], f'{style} {vp}: {t["problems"][:3]}')
            o = rig.overlap()
            check(not o['problems'] and p['bodies'] == 1, f'{style} {vp}: {o["problems"][:3]}')
            n += 1
    return f'{n} style x viewport runs after 3 updates each: visible body, 0 text/overlap problems, 1 body'


@case('S15', 'all styles at 1/1,000/30,000 rows, small and maximum row limit, incompleteness')
def s15(rig):
    def rows_n(n):
        return [{'category': f'item {i:05d}', 'total': (n - i) % 997 + 1} for i in range(n)]
    # Hard-coded expected mark counts for this fixture (Y2: never computed by the production code under
    # test). split = item-share segments + value-share segments + 3 legend keys; rows = N items + one fold
    # per class with members left; twin = 3 class rows. 1000 rows classify 552/223/225, 30000 16550/6702/6748.
    literal = {('split', 1, 6): 5, ('split', 1000, 6): 9, ('split', 30000, 6): 9,
               ('rows', 1, 6): 1, ('rows', 1000, 6): 9, ('rows', 30000, 6): 9,
               ('twin', 1, 6): 3, ('twin', 1000, 6): 3, ('twin', 30000, 6): 3,
               ('rows', 1000, 500): 503, ('rows', 1000, 1): 4}
    def expected_marks(style, n, limit=6):
        want = literal[(style, n, limit)]
        if style == 'rows' and n == 1000:  # the literal must agree with the independent reference
            check(len(ref.fold(ref_model(rows_n(n))['rows'], limit)) == want, f'reference disagrees with literal {want}')
        return want
    out = []
    for style in ('split', 'rows', 'twin'):
        for n in (1, 1000, 30000):
            p = rig.mount(rows_n(n), abc_objects(style))
            healthy(p)
            check(p['style'] == style, f'{style} n={n}: {p["state"]}')
            want = expected_marks(style, n)
            check(len(p['marks']) == want, f'{style} n={n}: {len(p["marks"])} marks, expected exactly {want}')
            out.append(f'{style}/{n}: {len(p["marks"])} marks {rig.mount_ms:.0f}ms')
    # fix round 4 (item 1): a short card shows fewer than the author's Rows (the rest fold; fix4 H01/H02),
    # so the 500-row limit is checked on a card tall enough to hold 500 rows
    p = rig.mount(rows_n(1000), abc_objects('rows', abcSettings={'rowLimit': 500}), vp=(360, 16000))
    healthy(p)
    want = expected_marks('rows', 1000, 500)
    check(len(p['marks']) == want, f'rowLimit 500 drew {len(p["marks"])} marks for 1000 rows, expected {want}')
    p = rig.mount(rows_n(1000), abc_objects('rows', abcSettings={'rowLimit': 1}), segment=True)
    healthy(p)
    want1 = expected_marks('rows', 1000, 1)
    check(p['notices'] == [STR['Abc_Notice_Partial']] and len(p['marks']) == want1, f'N=1 + segment drew {len(p["marks"])} marks (expected exactly {want1}), notices {p["notices"]}')
    return '; '.join(out) + f'; rowLimit 500 -> {want} marks for 1000 rows, N=1 + segment -> exactly {want1} marks and the partial notice'


# ─── L: licensing in ABC mode (scope section 8) ─────────────────────

def plans(*states, available=True, unsupported=False):
    return {'isLicenseInfoAvailable': available, 'isLicenseUnsupportedEnv': unsupported,
            'plans': [{'state': s, 'spIdentifier': f'plan-{i}'} for i, s in enumerate(states)]}


def renders(p):
    return p['display'] != 'none' and p['style'] is not None


@case('L01', 'any Active plan ID, old or new, opens ABC')
def l01(rig):
    for ident in ('progress-bar-card-monthly', 'new-premium-2027', 'x'):
        p = rig.mount(pareto_rows(), abc_objects('rows'), licencePlans={'isLicenseInfoAvailable': True, 'isLicenseUnsupportedEnv': False, 'plans': [{'state': 1, 'spIdentifier': ident}]})
        healthy(p)
        check(renders(p) and p['notices2'] == 0, f'{ident}: blocked')
    return '3 Active plan identifiers render ABC, 0 licence notifications'


@case('L02', 'a Warning (grace) plan opens ABC; Inactive beside it does not block')
def l02(rig):
    p = rig.mount(pareto_rows(), abc_objects('twin'), licencePlans=plans(2))
    healthy(p)
    check(renders(p), 'Warning blocked')
    p = rig.mount(pareto_rows(), abc_objects('twin'), licencePlans=plans(0, 2))
    check(renders(p), 'Inactive + Warning blocked')
    return 'Warning and Inactive+Warning render'


@case('L03', 'a definitive no-usable-plan answer blocks ABC and raises the platform notice')
def l03(rig):
    for name, pl in (('no plans', plans()), ('inactive only', plans(0, 0))):
        p = rig.mount(pareto_rows(), abc_objects('split'), licencePlans=pl)
        check(not p['pageErrors'] and not p['failed'], f'{name}: errors')
        check(p['display'] == 'none' and p['notices2'] == 1, f'{name}: display {p["display"]!r} notices {p["notices2"]}')
        check(p['finished'] == p['started'], f'{name}: events {p["started"]}/{p["finished"]}')
    return 'empty plan list and Inactive-only both hide the visual, notify once, events balanced'


@case('L04', 'absent API, service error, info unavailable, unsupported environment all fail open')
def l04(rig):
    variants = {
        'absent API': {'noLicenseManager': True},
        'service error': {'licenceReject': True},
        'info unavailable': {'licencePlans': plans(available=False)},
        'unsupported env': {'licencePlans': plans(unsupported=True)},
    }
    for name, extra in variants.items():
        p = rig.mount(pareto_rows(), abc_objects('rows'), **extra)
        healthy(p)
        check(renders(p) and p['notices2'] == 0, f'{name}: blocked')
    return '4 fail-open variants render ABC with no licence notice'


@case('L05', 'suite key: an invalid or replaced key grants nothing (a real grant needs the signing key)')
def l05(rig):
    rows = pareto_rows()
    objs = render.deep_merge(abc_objects('split'), {'licence': {'key': 'NCX1.bm90LWEta2V5.c2lnbmF0dXJl'}})
    p = rig.mount(rows, objs, licencePlans=plans())
    check(p['display'] == 'none', 'an unsigned key opened the gate')
    p = rig.update(objects=render.deep_merge(abc_objects('split'), {'licence': {'key': 'garbage'}}))
    rig.page.wait_for_timeout(300)
    p = rig.probe()
    check(p['display'] == 'none' and not p['pageErrors'], 'a replacement key opened the gate')
    p = rig.mount(rows, objs)
    healthy(p)
    check(renders(p), 'a bad key blocked a licensed user')
    return 'forged NCX1 key and its replacement stay blocked with no plan; a bad key never blocks an Active plan. Grant path NOT exercised (needs the private signing key)'


@case('L06', 'destroy while the licence check is in flight: no redraw, no error')
def l06(rig):
    rows = pareto_rows()
    for pl in (plans(1), plans()):
        rig.close()
        width, height = render.VIEWPORTS['narrow']
        rig.ctx, rig.page, rig.errors = render.make_page(rig.browser, width, height, rig.bundle)
        config = render.deep_merge({'width': width, 'height': height, 'rows': rows, 'objects': abc_objects('rows'), 'strings': STR, 'licencePlans': pl, 'licenceDelayMs': 250}, render.THEMES['light'])
        # fix round 4: mount, read and destroy in ONE page task, so the 250 ms licence answer cannot land
        # between them on a loaded machine (seen at load 76: started 2 (was 1), an update from before destroy)
        before = rig.page.evaluate('c => { TBH.mountVisual(c); const s = TBH.instances.host.receipts.started; TBH.instances.host.visual.destroy(); return s; }', config)
        rig.page.evaluate('TBH.settle()')
        rig.page.wait_for_timeout(200)
        r = rig.page.evaluate('({s: TBH.instances.host.receipts.started, f: TBH.instances.host.receipts.failed, n: TBH.instances.host.receipts.licenceNotices, c: TBH.instances.host.receipts.licenceCalls})')
        check(r['c'] == 1, f'licence calls {r["c"]}')
        check(r['s'] == before and not r['f'] and not rig.errors and r['n'] == 0, f'after destroy: started {r["s"]} (was {before}) failed {r["f"]} notices {r["n"]} errors {rig.errors}')
    return 'Active and no-plan answers arriving 250 ms after destroy cause 0 updates, 0 notices, 0 errors'


# ─── C: Codex review findings (fix batch) ───────────────────────────

def rows_n_desc(n):
    return [{'category': f'item {i:05d}', 'total': (n - i) * 3 + 1} for i in range(n)]


def classes_by_index(model, n):
    by = {r['index']: r['cls'] for r in model['rows']}
    return ''.join(by[i] for i in range(n))


@case('C01', 'cut-off comparison is precision-aware in the value domain (no fixed epsilon)')
def c01(rig):
    grid = (([799999999995, 150000000000, 50000000005], 'before', 'AAB'),
            ([800000000005, 150000000000, 49999999995], 'after', 'BCC'),
            ([80, 15, 5], 'before', 'ABC'), ([80, 15, 5], 'after', 'ABC'),
            ([0.8, 0.15, 0.05], 'before', 'ABC'), ([0.8, 0.15, 0.05], 'after', 'ABC'),
            ([8e11, 1.5e11, 5e10], 'before', 'ABC'), ([8e11, 1.5e11, 5e10], 'after', 'ABC'),
            ([90, 10], 'before', 'AB'), ([90, 10], 'after', 'BC'))
    got = []
    for values, rule, want in grid:
        cls = classes_by_index(classify(values, rule=rule), len(values))
        check(cls == want, f'{rule} {values}: {cls}, expected {want}')
        got.append(cls)
    p = rig.mount([{'category': c, 'total': v} for c, v in zip('xyz', grid[0][0])], abc_objects('rows'))
    healthy(p)
    rendered = sorted((mark_name(m), mark_class(m)) for m in p['marks'])
    check(rendered == [('x', 'A'), ('y', 'A'), ('z', 'B')], f'rendered {rendered}')
    return f'{len(grid)} value/rule cases -> {got}; the 1e12-scale before case renders x A, y A, z B'


@case('C02', 'tie-break is identity key, then original index; the label never participates')
def c02(rig):
    s = dict(DEFAULTS, aCut=50)
    r = pure([{'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['Zulu', 'Alpha']), 0, s], 'keyOf': ['a', 'z']},
              {'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['Alpha', 'Zulu']), 0, s], 'keyOf': ['a', 'z']},
              {'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['Zulu', 'Alpha']), 0, s], 'keyOf': ['k', 'k']},
              {'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['Alpha', 'Zulu']), 0, s]}])
    got = [classes_by_index(m, 2) for m in r]
    check(got == ['AB', 'AB', 'AB', 'AB'], f'classes by index {got} (want AB for key a<z, equal keys and no keys alike)')
    seen = []
    for labels in (('Zulu', 'Alpha'), ('Alpha', 'Zulu')):
        p = rig.mount([{'category': labels[0], 'total': 50}, {'category': labels[1], 'total': 50}], abc_objects('rows', abcSettings={'aCut': 50}))
        healthy(p)
        by = {}
        for i, m in enumerate(p['marks']):
            by[tuple(rig.act(i)['select'][0]['keys'])] = mark_class(m)
        seen.append(by)
    check(seen[0] == seen[1] == {('cat:0',): 'A', ('cat:1',): 'B'}, f'rendered classes changed with the labels: {seen}')
    return 'pure: key a/z, equal keys, no keys -> index 0 A, index 1 B under both label orders; rendered cat:0 A, cat:1 B before and after swapping the labels'


C03_FONTS = (9, 12, 20, 36)
C03_WIDTHS = (240, 360, 720, 1024)


@case('C03', 'font 9-36 x width 240/360/720/1024: visible text never clips, overlaps, truncates or breaks mid-word')
def c03(rig):
    rows = pareto_rows()
    n, worst = 0, []
    for style in ('split', 'rows', 'twin'):
        for font in C03_FONTS:
            for width in C03_WIDTHS:
                p = rig.mount(rows, abc_objects(style, timeBreakdownStyle={'categoryFontSize': font}), vp=(width, 720))
                healthy(p)
                t = rig.text_bounds()
                if t['problems']:
                    worst.append(f'{style} f{font} w{width}: {t["problems"][:2]}')
                n += 1
    check(not worst, f'{len(worst)} of {n} layouts have text problems: {worst[:4]}')
    frac = 0
    for style in ('split', 'rows', 'twin'):
        for width in (240, 720):
            p = rig.mount(rows, abc_objects(style, abcSettings={'aCut': 66.666666, 'bCut': 93.333333}), vp=(width, 720))
            healthy(p)
            t = rig.text_bounds()
            check(not t['problems'], f'{style} w{width} fractional cut-offs: {t["problems"][:3]}')
            long_cut = re.findall(r'\d+\.\d{2,}%', p['text'])
            check(not long_cut, f'{style} w{width}: cut-off shown with 2+ decimals {long_cut[:3]}')
            tips = [rig.act(i, 'mousemove')['tip'][0] for i in range(len(p['marks']))]
            rules = {dict(tp['items']).get(STR['Abc_Tip_Rule']) for tp in tips} - {None}
            check(rules and all('66.666666%' in x and '93.333333%' in x for x in rules), f'{style}: rule text {rules} (configured precision expected)')
            frac += 1
    return f'{n} layouts (3 styles x fonts {C03_FONTS} x widths {C03_WIDTHS}, height 720) with a visible body and 0 text problems; cut-offs 66.666666/93.333333 show at most 1 decimal on the chart in {frac} renders; their rule tooltips state 66.666666%/93.333333%'


@case('C04', 'rowLimit is a whole number 1..500; a saved value above that clamps to 500; cost at limit 500 with 30,000 rows')
def c04(rig):
    r = pure([{'fn': 'checkAbcSettings', 'args': [dict(DEFAULTS, rowLimit=v)]} for v in (1, 500, 501, 30000)])
    check([x['ok'] for x in r] == [True, True, False, False], f'checkAbcSettings {[x["ok"] for x in r]}')
    rows = pareto_rows()
    # fix round 4 (item 1): a short card shows fewer than the author's Rows (the rest fold; fix4 H01/H02),
    # so the clamped limit is read on a card tall enough to hold every row it allows
    p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': 501}), vp=(360, 1600))
    healthy(p)
    items501 = sum(1 for m in p['marks'] if (m.get('data') or {}).get('abcKind') == 'item')
    check(p['state'] is None and items501 == len(rows), f'501 should clamp to 500 (all {len(rows)} rows individual): state {p["state"]}, {items501} rows')
    slice_ = rig.page.evaluate("""() => {
      let hit = null;
      const visit = v => { if (!v || typeof v !== 'object' || hit) return;
        const d = v.control && v.control.properties && v.control.properties.descriptor;
        if (d && d.propertyName === 'rowLimit') { hit = { description: v.description, options: v.control.properties.options || null }; return; }
        for (const c of Object.values(v)) visit(c); };
      visit(TBH.instances.host.visual.getFormattingModel());
      return hit; }""")
    check(slice_ and '1 to 500' in (slice_['description'] or ''), f'rowLimit slice {slice_}')
    caps = json.loads((HERE.parent / 'capabilities.json').read_text())
    cap_desc = json.dumps(caps['objects']['abcSettings']['properties']['rowLimit'])
    big = rows_n_desc(30000)
    p = rig.mount(big, abc_objects('rows', abcSettings={'rowLimit': 500}), vp=(360, 16000))
    healthy(p)
    nodes = rig.page.evaluate("document.querySelectorAll('.tb-abc-layer *').length")
    items = sum(1 for m in p['marks'] if ((m.get('data') or {}).get('abcKind') or ('fold' if 'tb-abc-row-fold' in m['cls'] else 'item')) == 'item')
    check(items == 500, f'{items} individual rows at limit 500')
    check(update_total(rig, '30000 rows at limit 500') < 5000, f'30000 rows at limit 500: visual.update {rig.update_ms} ms (mount {rig.mount_ms:.0f} ms)')
    return f'checkAbcSettings 1/500/501/30000 -> ok,ok,no,no; a saved 501 renders clamped ({items501} rows, no state); pane description "{slice_["description"]}"; 30,000 rows at limit 500: {rig.mount_ms:.0f} ms (visual.update {rig.update_ms} ms), {nodes} nodes, {len(p["marks"])} marks (capabilities rowLimit {cap_desc})'


HC_YELLOW = {'hcForeground': '#ffff00', 'hcBackground': '#000000'}


@case('C05', 'HC Rows: only opaque system colours; the prior-share region is background, never a translucent blend')
def c05(rig):
    rows, m = pareto_expected()
    p = rig.mount(rows, abc_objects('rows'), theme='hc', vp='wide', **HC_YELLOW)
    healthy(p)
    info = rig.page.evaluate("""() => ({
      translucent: Array.from(document.querySelectorAll('.tb-abc, .tb-abc *')).filter(e => parseFloat(getComputedStyle(e).opacity) < 1).map(e => e.className),
      colours: Array.from(new Set(Array.from(document.querySelectorAll('.tb-abc, .tb-abc *')).flatMap(e => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor]))),
    })""")
    check(not info['translucent'], f'translucent nodes {info["translucent"][:4]}')
    check(rgb_set(info['colours']) <= {(255, 255, 0), (0, 0, 0)}, f'non-system colours {rgb_set(info["colours"]) - {(255, 255, 0), (0, 0, 0)}}')
    img = rig.shot()
    rects = rig.page.evaluate("""() => Array.from(document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head)')).map(r => {
      const t = r.querySelector('.tb-abc-track').getBoundingClientRect(), o = r.querySelector('.tb-abc-own').getBoundingClientRect();
      return { left: t.left, right: t.right, top: t.top, bottom: t.bottom, ownLeft: o.left };
    })""")
    guides = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-cut, .tb-abc-cut-guide')).map(e => e.getBoundingClientRect().left)")
    sampled, bad = 0, []
    for r in rects:
        if r['ownLeft'] - r['left'] < 12:
            continue
        y = int((r['top'] + r['bottom']) / 2)
        for x in range(int(r['left']) + 4, int(r['ownLeft']) - 3, 3):
            if any(abs(x - g) < 4 for g in guides):
                continue
            px = img.getpixel((x, y))
            sampled += 1
            if px != (0, 0, 0):
                bad.append((x, y, px))
    check(sampled >= 50, f'only {sampled} prior-region pixels sampled')
    check(not bad, f'{len(bad)} of {sampled} prior-region pixels are not the background: {bad[:3]}')
    return f'yellow-on-black HC rows: 0 translucent nodes, colours only #ffff00/#000000, {sampled} prior-region interior pixels all #000000'


# Shared context lines: every mark's tooltip carries them and its accessible DESCRIPTION reads them
# (fix round 2 adds Ranked by and Excluded to Rule/Data); the accessible name keeps the mark's own figures.
SHARED_TIP_KEYS = ('Abc_Tip_Rule', 'Abc_Tip_Data', 'Abc_Tip_RankedBy', 'Abc_Tip_Excluded')


def tooltip_figures(items):
    return [(k, v) for k, v in items if k not in tuple(STR[x] for x in SHARED_TIP_KEYS)]


@case('C06', 'every focusable mark has an accessible name carrying its tooltip figures')
def c06(rig):
    rows = pareto_rows()
    n = 0
    for style in ('split', 'rows', 'twin'):
        p = rig.mount(rows, abc_objects(style), vp='wide')
        healthy(p)
        # fix round 1 (F10): pointer-only duplicates (Split bar segments) are no tab stop and are
        # hidden from assistive technology; every FOCUSABLE mark carries the figures
        all_names = rig.aria_names()
        focusable = [i for i, m in enumerate(p['marks']) if m['tab'] >= 0]
        names = [all_names[i] for i in focusable]
        check(names and len(focusable) == (3 if style != 'rows' else len(p['marks'])), f'{style}: {len(focusable)} focusable marks of {len(p["marks"])}')
        for i, name in zip(focusable, names):
            tip = rig.act(i, 'mousemove')['tip'][0]
            for k, v in tooltip_figures(tip['items']):
                check(v in name, f'{style} mark {i}: accessible name {name!r} lacks {k} {v!r}')
            desc = rig.page.evaluate("i => { const m = document.querySelectorAll('.tb-abc-mark')[i]; const d = document.getElementById(m.getAttribute('aria-describedby') || ''); return d ? d.textContent : ''; }", i)
            ranked = dict(tip['items']).get(STR['Abc_Tip_RankedBy'])
            check(ranked and f"{STR['Abc_Tip_RankedBy']}: {ranked}" in desc, f'{style} mark {i}: description {desc!r} lacks the ranking source {ranked!r}')
            n += 1
    return f'{n} marks across 3 styles: each accessibility-tree name carries every tooltip figure; the shared lines (Rule, Data, Ranked by, Excluded) are its description, which names the ranking source'


ABC_TB_SLICES = {'categoryFontSize', 'categoryFontFamily', 'categoryBold', 'categoryItalic', 'categoryUnderline', 'valueUnit'}


@case('C07', 'ABC hides the Time breakdown controls it ignores; each visible one changes the render; nothing is reset')
def c07(rig):
    rows = pareto_rows()
    hidden_vals = {'showSegmentLabels': False, 'showSegmentValues': False, 'barHeight': 26, 'segment1Color': {'solid': {'color': '#123456'}}}
    objs = abc_objects('split', timeBreakdownStyle=dict(hidden_vals), axisSettings={'showXTitle': True})
    p = rig.mount(rows, objs)
    healthy(p)
    found = rig.descriptors()['found']
    vs = {f['property'] for f in found if f['object'] == 'timeBreakdownStyle'}
    check(vs == ABC_TB_SLICES, f'ABC Time breakdown card shows {sorted(vs)}, expected {sorted(ABC_TB_SLICES)}')
    check(not any(f['object'] == 'axisSettings' for f in found), 'Axis titles card visible in ABC mode')
    probe = """() => ({ text: document.querySelector('.tb-abc').textContent,
      font: getComputedStyle(document.querySelector('.tb-abc-legend-name')).fontSize })"""
    base = rig.page.evaluate(probe)
    changed = {}
    for prop, value in (('valueUnit', 'hours'), ('categoryFontSize', 16)):
        rig.update(objects=render.deep_merge(objs, {'timeBreakdownStyle': {prop: value}}))
        now = rig.page.evaluate(probe)
        changed[prop] = now != base
    check(all(changed.values()), f'visible slices that change nothing: {[k for k, v in changed.items() if not v]}')
    p = rig.update(objects=render.deep_merge(objs, {'displayMode': {'mode': 'timeBreakdown'}}))
    d = {(f['object'], f['property']): f['value'] for f in rig.descriptors()['found']}
    check(d.get(('timeBreakdownStyle', 'showSegmentLabels')) is False and d.get(('timeBreakdownStyle', 'barHeight')) == 26, 'hidden values did not survive ABC')
    check(p['persist'] == 0, f'{p["persist"]} persist calls')
    return f'ABC Time breakdown slices = {sorted(vs)}, Axis titles hidden; unit/font each change the ABC render {changed}; hidden values survive into Time breakdown; 0 persist calls (Time breakdown pane vs main: tests/pane_check.py)'


@case('C09', 'Rows item and fold tooltips carry the Rule and Data lines')
def c09(rig):
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('rows'))
    healthy(p)
    kinds = set()
    for i, mk in enumerate(p['marks']):
        items = dict(rig.act(i, 'mousemove')['tip'][0]['items'])
        kind = 'fold' if 'tb-abc-row-fold' in mk['cls'] else 'item'
        kinds.add(kind)
        check(STR['Abc_Tip_Rule'] in items and STR['Abc_Tip_Data'] in items, f'{kind} {mark_name(mk)!r} tooltip lacks Rule/Data: {sorted(items)}')
        check(items[STR['Abc_Tip_Data']] == STR['Abc_Data_Complete'], f'Data line {items[STR["Abc_Tip_Data"]]!r}')
    check(kinds == {'item', 'fold'}, f'precondition: only {kinds}')
    return f'{len(p["marks"])} rows marks (items and folds) carry Rule and Data'


@case('C10', 'a received count that reaches or exceeds the cap says so (30,000 and 30,001)')
def c10(rig):
    out = []
    for n in (30000, 30001):
        p = rig.mount(rows_n_desc(n), abc_objects('split'))
        healthy(p)
        shown = f'{n:,}'
        check(len(p['notices']) == 1 and shown in p['notices'][0] and 'reaches or exceeds' in p['notices'][0], f'{n}: notice {p["notices"]}')
        data = dict(rig.act(0, 'mousemove')['tip'][0]['items']).get(STR['Abc_Tip_Data'], '')
        check('reaches or exceeds' in data and shown in data, f'{n}: Data tooltip {data!r}')
        out.append(p['notices'][0])
    comp = pure([{'fn': 'completenessOf', 'args': [False, 30001]}])[0]
    check(comp == 'unverified', comp)
    return f'notices {out}; the Data tooltip states the same'


# ─── R: impeccable finish review (fix batch) ────────────────────────

SPLIT_OUT_JS = """() => Array.from(document.querySelectorAll('.tb-abc-split-block')).map(b => ({
  segs: Array.from(b.querySelectorAll('.tb-abc-seg')).map(s => { const r = s.getBoundingClientRect(); return { cls: s.dataset.abcClass, left: r.left, right: r.right, top: r.top, bottom: r.bottom }; }),
  callouts: Array.from(b.querySelectorAll('.tb-abc-seg-out')).map(c => { const r = c.getBoundingClientRect(); const t = c.querySelector('.tb-abc-seg-tick'); const tr = t ? t.getBoundingClientRect() : null;
    return { cls: c.dataset.abcClass, left: r.left, right: r.right, top: r.top, bottom: r.bottom, tick: tr && { x: tr.left + tr.width / 2, h: tr.height, top: tr.top, bottom: tr.bottom } }; }),
  bar: (() => { const r = b.querySelector('.tb-abc-split-bar').getBoundingClientRect(); return { left: r.left, right: r.right, bottom: r.bottom }; })(),
  fallback: b.querySelectorAll('.tb-abc-split-outside-item').length,
}))"""


def check_callouts(blocks, where):
    """Every outside label hangs from its own segment's end: right-anchored (label ends at the
    segment end) unless that would leave the bar, then left-anchored (starts there). Its leader
    runs from just under the bar to the label, at the segment end; labels never overlap and no
    leader passes through another label. Returns (callout count, deepest tier offset px)."""
    n, deepest = 0, 0.0
    for bi, b in enumerate(blocks):
        check(b['fallback'] == 0, f'{where} block {bi}: fell back to a row of {b["fallback"]} unanchored labels')
        cs = b['callouts']
        for c in cs:
            seg = next((s for s in b['segs'] if s['cls'] == c['cls']), None)
            check(seg is not None, f'{where}: callout for {c["cls"]} has no segment')
            width = c['right'] - c['left']
            ends_here = abs(c['right'] - seg['right']) <= 1.5
            starts_here = abs(c['left'] - seg['right']) <= 1.5
            # hanging right (label starts at the segment end) is allowed only at the bar start, or when
            # hanging left would put the label on a label that itself hangs right from a bar-start segment
            fits_left = seg['right'] - width >= b['bar']['left'] - 0.5
            lx = (seg['right'] - width, seg['right'])
            on_right_hanger = any(o is not c and lx[0] < o['right'] + 4 and o['left'] < lx[1] + 4
                                  and abs(o['left'] - next(s for s in b['segs'] if s['cls'] == o['cls'])['right']) <= 1.5 for o in cs)
            check(ends_here or (starts_here and (not fits_left or on_right_hanger)),
                  f'{where}: {c["cls"]} label {c["left"]:.1f}..{c["right"]:.1f} vs its segment end {seg["right"]:.1f} (fits hanging left: {fits_left})')
            t = c['tick']
            check(t and abs(t['x'] - seg['right']) <= 1.5, f'{where}: {c["cls"]} leader {t} vs segment end {seg["right"]:.1f}')
            check(0 <= t['top'] - b['bar']['bottom'] <= 8, f'{where}: {c["cls"]} leader starts {t["top"] - b["bar"]["bottom"]:.1f}px under the bar')
            check(abs(t['bottom'] - (c['top'] + 6)) <= 1.5, f'{where}: {c["cls"]} leader ends at {t["bottom"]:.1f}, label content at {c["top"] + 7:.1f}')
            deepest = max(deepest, t['h'] - 6)
            n += 1
        tops = [c['tick']['top'] for c in cs]
        check(not tops or max(tops) - min(tops) <= 0.5, f'{where}: leaders start at different heights {tops}')
        for i, a in enumerate(cs):
            for j, o in enumerate(cs):
                if i == j:
                    continue
                # a label's box includes its transparent 7px leader lane on top; compare the content under it
                check(not (a['left'] < o['right'] + 2 and o['left'] < a['right'] + 2 and a['top'] + 6 < o['bottom'] and o['top'] + 6 < a['bottom']),
                      f'{where}: labels {a["cls"]} and {o["cls"]} overlap')
                tx = a['tick']['x']
                check(not (o['left'] - 1 < tx < o['right'] + 1 and a['tick']['top'] < o['bottom'] and o['top'] + 6 < a['tick']['bottom']),
                      f'{where}: the {a["cls"]} leader passes through the {o["cls"]} label')
    return n, deepest


@case('R01', 'Split outside labels sit at their own segment (right end, 6px leader); never an unanchored row')
def r01(rig):
    tiny = [{'category': f'c{i}', 'total': (100000 if i == 0 else 1)} for i in range(30)]
    anchored = 0
    for vp in ('narrow', 'wide'):
        p = rig.mount(tiny, abc_objects('split'), vp=vp)
        healthy(p)
        blocks = rig.page.evaluate(SPLIT_OUT_JS)
        n, deepest = check_callouts(blocks, vp)
        check(deepest <= 0.5, f'{vp}: separate bars need no stacked tier ({deepest:.1f}px)')
        anchored += n
        check(n == 2, f'{vp}: {n} anchored labels, expected 2 (A on items, C on value)')
        t = rig.text_bounds()
        check(not t['problems'], f'{vp}: {t["problems"][:3]}')
    # two labels that clash (pareto value bar at 360): both stay anchored, strictly (no unanchored row)
    p = rig.mount(pareto_rows(), abc_objects('split'), vp='narrow')
    healthy(p)
    blocks = rig.page.evaluate(SPLIT_OUT_JS)
    n, _ = check_callouts(blocks, 'pareto 360')
    check(n >= 2, f'precondition: pareto at 360 should put 2+ labels outside, got {n}')
    anchored += n
    p = rig.mount([{'category': c, 'total': v} for c, v in zip('xyz', (80, 15, 5))], abc_objects('split'), vp=(240, 520))
    healthy(p)
    t = rig.text_bounds()
    check(not t['problems'], f'[80,15,5] at 240: {t["problems"][:3]}')
    return f'tiny tail at 360 and 1024 plus the pareto clash at 360: {anchored} labels anchored at their own segment end with a leader, no unanchored row; [80,15,5] at 240 has no overlap'


@case('R02', 'a fold reads "N more" only when its class shows an individual row; otherwise "N items"')
def r02(rig):
    rows, m = pareto_expected()
    v = fold_view(m, 6)
    want = [fold_name(v, e['fold']) for e in v if e['kind'] == 'fold']
    more = STR['Abc_More'].replace('{0}', '')
    check(any(more in w for w in want) and any(more not in w for w in want), f'precondition: fold names {want} need both kinds')
    p = rig.mount(rows, abc_objects('rows'))
    healthy(p)
    got = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-row-fold .tb-abc-name')).map(e => e.textContent)")
    check(got == want, f'fold names {got}, expected {want}')
    return f'N=6 folds read {got}'


@case('R03', 'Split and Twin scale with height: content reaches at least 60% of the card and never overflows it')
def r03(rig):
    rows = pareto_rows()
    out = []
    bottom_js = "() => { const c = document.querySelector('.tb-abc-layer').getBoundingClientRect(); return Math.max(...Array.from(document.querySelectorAll('.tb-abc *')).map(e => e.getBoundingClientRect().bottom)) - c.top; }"
    for style in ('split', 'twin'):
        ends = {}
        for w, h in ((1024, 560), (360, 520), (720, 560), (720, 900)):
            p = rig.mount(rows, abc_objects(style), vp=(w, h))
            healthy(p)
            ends[(w, h)] = bottom = rig.page.evaluate(bottom_js)
            check(bottom <= h, f'{style} {w}x{h}: content overflows ({bottom:.0f} of {h})')
            # caps follow the card height (L4), so the floor holds at 720x900 too (no exemption)
            check(bottom >= 0.6 * h, f'{style} {w}x{h}: content ends at {bottom:.0f} of {h}')
            out.append(f'{style} {w}x{h} {bottom:.0f}')
        check(ends[(720, 900)] > ends[(720, 560)], f'{style}: 720x900 content {ends[(720, 900)]:.0f} did not grow over 720x560 {ends[(720, 560)]:.0f}')
    return '; '.join(out)


ROWS_GEOM_JS = """() => {
  const rows = Array.from(document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head)'));
  const tracks = rows.map(r => r.querySelector('.tb-abc-track').getBoundingClientRect());
  const names = rows.map(r => { const n = r.querySelector('.tb-abc-name'); const b = n.getBoundingClientRect(); return b.left + Math.min(n.scrollWidth, b.width); });
  const head = document.querySelector('.tb-abc-row-head');
  const nameEls = rows.map(r => r.querySelector('.tb-abc-name'));
  return { lefts: tracks.map(t => t.left), widths: tracks.map(t => t.width), nameEnd: Math.max(...names),
    nameCol: Math.max(...nameEls.map(n => n.getBoundingClientRect().width)), natural: Math.max(...nameEls.map(n => n.scrollWidth)),
    list: document.querySelector('.tb-abc-rows').getBoundingClientRect().width,
    headNums: head ? Array.from(head.querySelectorAll('.tb-abc-num')).filter(e => e.getBoundingClientRect().width > 0).map(e => e.textContent) : [],
    ticks: Array.from(document.querySelectorAll('.tb-abc-scale-tick')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.textContent),
    subgrid: CSS.supports('grid-template-columns', 'subgrid'),
    listCols: getComputedStyle(document.querySelector('.tb-abc-rows')).gridTemplateColumns };
}"""


@case('R04', 'Rows: every track starts at one x (subgrid); name column fits its text; under 480px Running drops and cut labels separate')
def r04(rig):
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('rows'), vp=(1024, 560))
    healthy(p)
    g = rig.page.evaluate(ROWS_GEOM_JS)
    check(g['subgrid'], 'this Chrome lacks subgrid')
    check(max(g['lefts']) - min(g['lefts']) <= 0.5, f'track lefts spread {min(g["lefts"]):.1f}..{max(g["lefts"]):.1f}')
    dead = min(g['lefts']) - g['nameEnd']
    check(dead <= 20, f'{dead:.0f}px of dead space between the longest name and the tracks at 1024')
    # fit-content(~34%): the name column is no wider than its longest name and no wider than ~34% of the list
    check(g['nameCol'] <= min(g['natural'], 0.345 * g['list']) + 1, f'name column {g["nameCol"]:.0f}px vs longest name {g["natural"]}px / 34% of {g["list"]:.0f}px')
    check('Running' in ' '.join(g['headNums']), f'1024 header {g["headNums"]}')
    p = rig.mount(rows, abc_objects('rows'), vp=(360, 520))
    healthy(p)
    n = rig.page.evaluate(ROWS_GEOM_JS)
    check(STR['Abc_Col_Running'] not in n['headNums'], f'360 header still has Running {n["headNums"]}')
    check('80%' in n['ticks'] and '95%' in n['ticks'], f'360 ticks {n["ticks"]}')
    check(min(n['widths']) >= 72, f'360 track width {min(n["widths"]):.0f}')
    check(max(n['lefts']) - min(n['lefts']) <= 0.5, '360 track lefts differ')
    tip = dict(rig.act(0, 'mousemove')['tip'][0]['items'])
    check(STR['Abc_Tip_Running'] in tip and tip[STR['Abc_Tip_Running']] in rig.aria_names()[0], 'Running left the tooltip/accessible name')
    t = rig.text_bounds()
    check(not t['problems'], f'360: {t["problems"][:3]}')
    p = rig.mount(rows, abc_objects('rows'), vp=(1024, 560), before="CSS.supports = () => false")
    healthy(p)
    f = rig.page.evaluate(ROWS_GEOM_JS)
    t = rig.text_bounds()
    check(not t['problems'] and len(p['marks']) == len(rig.aria_names()), f'no-subgrid fallback: {t["problems"][:3]}')
    return (f'Chrome {rig.browser.version}: 1024 tracks at x={min(g["lefts"]):.1f} (spread {max(g["lefts"]) - min(g["lefts"]):.2f}), name column {g["nameCol"]:.0f}px of {g["list"]:.0f}px (longest name {g["natural"]}px), dead space {dead:.0f}px, list columns "{g["listCols"]}"; '
            f'360: header {n["headNums"]}, ticks {n["ticks"]}, min track {min(n["widths"]):.0f}px; forced no-subgrid fallback renders with 0 text problems')


@case('R05', 'HC hatch: chip letter on an inset opaque plate inside a 3px hatch frame; split label on hatch padded 2px 5px')
def r05(rig):
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('split'), theme='hc', vp='wide', **HC_YELLOW)
    healthy(p)
    r = rig.page.evaluate("""() => {
      const chips = Array.from(document.querySelectorAll('.tb-abc-chip')).filter(c => c.style.backgroundImage.includes('repeating-linear-gradient'));
      const plates = chips.map(c => { const b = c.getBoundingClientRect(), l = c.querySelector('.tb-abc-chip-letter'), lb = l.getBoundingClientRect();
        return { insets: [lb.left - b.left, lb.top - b.top, b.right - lb.right, b.bottom - lb.bottom], bg: getComputedStyle(l).backgroundColor }; });
      const labels = Array.from(document.querySelectorAll('.tb-abc-seg')).filter(s => s.style.backgroundImage.includes('repeating-linear-gradient')).map(s => s.querySelector('.tb-abc-seg-label')).filter(Boolean).map(l => getComputedStyle(l).padding);
      return { plates, labels };
    }""")
    check(r['plates'], 'no hatched chips')
    for pl in r['plates']:
        check(all(abs(x - 3) <= 0.5 for x in pl['insets']) and pl['bg'] == 'rgb(0, 0, 0)', f'chip plate {pl}')
    check(r['labels'] and all(x == '2px 5px' for x in r['labels']), f'hatched segment label padding {r["labels"]}')
    return f'{len(r["plates"])} hatched chips: letter plate inset 3px on all sides, opaque background; {len(r["labels"])} hatched segment labels padded 2px 5px'


@case('R06', 'finish: twin range wording, one dashed guide per cut-off, centred cut labels, light prior, legend unit fallback')
def r06(rig):
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('twin'))
    healthy(p)
    ranges = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-twin-range')).map(e => e.textContent)")
    check(ranges == ['first 80%', 'next 15%', 'last 5%'], f'twin ranges {ranges}')
    p = rig.mount(rows, abc_objects('rows'), vp=(1024, 560))
    healthy(p)
    g = rig.page.evaluate("""() => {
      const rows = Array.from(document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head)')).map(r => r.querySelector('.tb-abc-track').getBoundingClientRect());
      const guides = Array.from(document.querySelectorAll('.tb-abc-cut-guide')).map(e => { const b = e.getBoundingClientRect(); return { x: b.left + b.width / 2, top: b.top, bottom: b.bottom, style: getComputedStyle(e).borderLeftStyle }; });
      const ticks = Array.from(document.querySelectorAll('.tb-abc-scale-tick')).filter(e => getComputedStyle(e).display !== 'none').map(e => { const b = e.getBoundingClientRect(); return { text: e.textContent, c: b.left + b.width / 2 }; });
      return { perTrack: document.querySelectorAll('.tb-abc-cut').length, guides, span: [Math.min(...rows.map(r => r.top)), Math.max(...rows.map(r => r.bottom))], ticks };
    }""")
    check(g['perTrack'] == 0 and len(g['guides']) == 2, f'{g["perTrack"]} per-track cut lines, {len(g["guides"])} guides')
    span = g['span'][1] - g['span'][0]
    for gd in g['guides']:
        check(gd['style'] == 'dashed' and gd['bottom'] - gd['top'] >= 0.9 * span, f'guide {gd} vs rows span {span:.0f}')
    for text, gd in zip(('80%', '95%'), g['guides']):
        tick = next((t for t in g['ticks'] if t['text'] == text), None)
        check(tick and abs(tick['c'] - gd['x']) <= 2, f'{text} label centre {tick} vs guide x {gd["x"]:.1f}')
    img = rig.shot()
    px = rig.page.evaluate("""() => { const r = Array.from(document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head)'))[3];
      const t = r.querySelector('.tb-abc-track').getBoundingClientRect(), o = r.querySelector('.tb-abc-own').getBoundingClientRect();
      return { prior: [Math.round(t.left + 6), Math.round(t.top + t.height / 2)], track: [Math.round(t.right - 4), Math.round(t.top + t.height / 2)] }; }""")
    prior, track = img.getpixel(tuple(px['prior'])), img.getpixel(tuple(px['track']))
    dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
    muted = next(iter(rgb_set([rig.page.evaluate("() => getComputedStyle(document.querySelector('.tb-abc-scale-tick')).color")])))
    old = tuple(t + 0.3 * (m - t) for t, m in zip(track, muted))   # 753c3c4: muted at opacity 0.3 over the track
    check(8 <= dist(prior, track) < 0.6 * dist(old, track), f'light prior {prior} on track {track}: distance {dist(prior, track):.1f}, old 30% muted {dist(old, track):.1f} (need >= 8 and < 60% of old)')
    p = rig.mount(rows, abc_objects('split'))
    legend = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-legend-line')).map(e => e.textContent)")
    amounts = legend[1::2]
    # fix round 2 (ruling 2026-11-17 s3): amounts carry no measure name standing in for a unit and never the
    # "min" pane default; the "Ranked by" caption names the measure (its real display name, never the role name)
    check(all('Avg Total Time' not in a and 'min' not in a and 'totalValue' not in a for a in amounts), f'no-unit legend amounts {amounts}')
    caption = rig.page.evaluate("() => (document.querySelector('.tb-abc-source') || {}).textContent || null")
    check(caption == 'Ranked by: Avg Total Time', f'ranking caption {caption!r}')
    p = rig.mount(rows, abc_objects('split', timeBreakdownStyle={'valueUnit': 't'}))
    legend2 = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-legend-line')).map(e => e.textContent)")[1::2]
    check(all(' t ' in a and 'Avg Total Time' not in a for a in legend2), f'unit legend amounts {legend2}')
    return (f'twin ranges {ranges}; rows: 2 dashed guides spanning >=90% of {span:.0f}px, labels centred within 2px; '
            f'prior {prior} on track {track} (distance {dist(prior, track):.1f} vs old {dist(old, track):.1f}); legend amounts {amounts[0]!r} / {legend2[0]!r}')


@case('R07', 'TB port: Split never scrolls on a narrow card when a tighter layout fits (source scrolled 7px at 176x456)')
def r07(rig):
    rows = pareto_rows()
    long_rows = [dict(r, category=r['category'] + ' — Regional Distribution Partner Network') for r in rows]
    # fix round 1 (F2): the body is the scroller and chrome may be shed, so the squeeze is visible only
    # as "nothing scrolls AND nothing is shed": both bar totals, three legend items with two detail lines
    js = """() => { const l = document.querySelector('.tb-abc-layer'), b = document.querySelector('.tb-abc');
      return [Math.max(l.scrollHeight - l.clientHeight, b.scrollHeight - b.clientHeight),
              document.querySelectorAll('.tb-abc-split-total').length,
              document.querySelectorAll('.tb-abc-legend-item').length,
              document.querySelectorAll('.tb-abc-legend-item > :not(.tb-abc-legend-head)').length]; }"""
    out = []
    for data, vp in ((rows, (176, 456)), (rows, (160, 456)), (long_rows, (296, 456)), (rows, (200, 456)), (rows, (360, 520))):
        p = rig.mount(data, abc_objects('split'), vp=vp)
        healthy(p)
        over, totals, items, lines = rig.page.evaluate(js)
        check(over <= 0, f'split {vp[0]}x{vp[1]} scrolls by {over}px')
        check((totals, items, lines) == (2, 3, 6), f'split {vp[0]}x{vp[1]} shed chrome instead of squeezing: totals {totals}, legend items {items}, detail lines {lines}')
        o = rig.overlap()
        check(not o['problems'], f'split {vp}: {o["problems"][:3]}')
        out.append(f'{vp[0]}x{vp[1]}')
    return 'split at ' + ', '.join(out) + ': no scroll, nothing shed (2 totals, 3 legend items, 6 detail lines), no overlap'


# ─── F: finish review round 2 (layout items L1-L5; "L" is taken by licensing) ──

@case('F01', 'L1 Split: clashing outside labels stack in tiers, each still anchored at its own segment end with a longer leader')
def f01(rig):
    rows = pareto_rows()
    out, tiers = [], 0
    for w, h, font in ((360, 520, 12), (240, 520, 12), (720, 560, 36)):
        p = rig.mount(rows, abc_objects('split', timeBreakdownStyle={'categoryFontSize': font}), vp=(w, h))
        healthy(p)
        blocks = rig.page.evaluate(SPLIT_OUT_JS)
        n, deepest = check_callouts(blocks, f'{w}x{h} f{font}')
        if deepest > 0.5:
            tiers += 1
        t = rig.text_bounds()
        check(not t['problems'], f'{w}x{h} f{font}: {t["problems"][:3]}')
        out.append(f'{w}x{h} f{font}: {n} anchored, deepest leader {6 + deepest:.0f}px')
    check(tiers >= 1, 'precondition: no layout exercised a stacked tier')
    return '; '.join(out)


ROWS_STACK_JS = """() => {
  const list = document.querySelector('.tb-abc-rows').getBoundingClientRect();
  const rows = Array.from(document.querySelectorAll('.tb-abc-row:not(.tb-abc-row-head)')).map(r => {
    const n = r.querySelector('.tb-abc-name'), t = r.querySelector('.tb-abc-track'), s = r.querySelector('.tb-abc-num'), c = r.querySelector('.tb-abc-chip');
    const nb = n.getBoundingClientRect(), tb = t.getBoundingClientRect(), sb = s.getBoundingClientRect(), cb = c.getBoundingClientRect();
    return { name: n.textContent, nTop: nb.top, nBottom: nb.bottom, nLeft: nb.left, nRight: nb.right, tTop: tb.top, tBottom: tb.bottom, tLeft: tb.left,
             sTop: sb.top, chipRight: cb.right, truncated: n.scrollWidth > n.clientWidth + 1 };
  });
  return { list: { left: list.left, right: list.right, width: list.width }, rows };
}"""


@case('F02', 'L2 Rows: when the name column would fall below ~6em, each name takes its own full-width line above its track')
def f02(rig):
    rows = pareto_rows()
    out = []
    for w, h, font in ((240, 520, 36), (240, 520, 20)):
        p = rig.mount(rows, abc_objects('rows', timeBreakdownStyle={'categoryFontSize': font}), vp=(w, h))
        healthy(p)
        g = rig.page.evaluate(ROWS_STACK_JS)
        bad = [r['name'] for r in g['rows'] if r['truncated']]
        check(not bad, f'{w} f{font}: {len(bad)} names truncated ({bad[:3]})')
        for r in g['rows']:
            check(r['nBottom'] <= r['tTop'] + 0.5 and r['nBottom'] <= r['sTop'] + 0.5, f'{w} f{font}: "{r["name"]}" is not above its track/Share ({r["nBottom"]:.1f} vs {r["tTop"]:.1f}/{r["sTop"]:.1f})')
            check(r['nRight'] - r['chipRight'] >= 0.8 * (g['list']['right'] - r['chipRight']), f'{w} f{font}: "{r["name"]}" line {r["nRight"] - r["chipRight"]:.0f}px is not full width')
        t = rig.text_bounds()
        check(not [x for x in t['problems'] if not x.startswith('clipped-y')], f'{w} f{font}: {t["problems"][:3]}')
        out.append(f'{w} f{font}: {len(g["rows"])} names on their own line, 0 truncated')
    p = rig.mount(rows, abc_objects('rows'), vp=(1024, 560))
    healthy(p)
    g = rig.page.evaluate(ROWS_STACK_JS)
    inline = all(r['nTop'] < r['tBottom'] and r['nBottom'] > r['tTop'] for r in g['rows'])
    check(inline, '1024 f12: names left their row (wide cards keep names inline)')
    out.append('1024 f12: names inline with their tracks')
    return '; '.join(out)


def head_nums(rig):
    return rig.page.evaluate("""() => Array.from(document.querySelectorAll('.tb-abc-row-head .tb-abc-num')).map(e => { const b = e.getBoundingClientRect(); return { text: e.textContent, left: b.left, right: b.right }; })""")


@case('F03', 'L3 Rows: the compact switch follows font size (width/font < 40), not a fixed 480px')
def f03(rig):
    rows = pareto_rows()
    out = []
    for w, h, font, want_running in ((720, 560, 36, False), (400, 560, 9, True), (1024, 560, 12, True), (360, 520, 12, False)):
        p = rig.mount(rows, abc_objects('rows', timeBreakdownStyle={'categoryFontSize': font}), vp=(w, h))
        healthy(p)
        nums = head_nums(rig)
        texts = [x['text'] for x in nums]
        has = STR['Abc_Col_Running'] in texts
        check(has == want_running, f'{w} f{font}: header {texts}, Running expected {want_running}')
        for a, b in zip(nums, nums[1:]):
            check(b['left'] - a['right'] >= 8, f'{w} f{font}: header "{a["text"]}" and "{b["text"]}" {b["left"] - a["right"]:.1f}px apart')
        if (w, font) == (720, 36):
            # the width Running gave up goes to the names, not the track
            g = rig.page.evaluate(ROWS_GEOM_JS)
            check(g['nameCol'] >= 0.4 * g['list'], f'720 f36: name column {g["nameCol"]:.0f}px of {g["list"]:.0f}px (< 40%) after Running dropped')
            texts = texts + [f'name column {g["nameCol"]:.0f}px of {g["list"]:.0f}px']
        out.append(f'{w} f{font}: {texts}')
    return '; '.join(out)


@case('F04', 'L4 Split and Twin: height caps follow the card, content reaches 75% of a 560px card and 60% of 900px')
def f04(rig):
    rows = pareto_rows()
    bottom_js = "() => { const c = document.querySelector('.tb-abc-layer').getBoundingClientRect(); return Math.max(...Array.from(document.querySelectorAll('.tb-abc *')).map(e => e.getBoundingClientRect().bottom)) - c.top; }"
    out = []
    for style in ('split', 'twin'):
        for w, h, floor in ((1024, 560, 0.75), (720, 560, 0.75), (720, 900, 0.6), (1024, 900, 0.6)):
            p = rig.mount(rows, abc_objects(style), vp=(w, h))
            healthy(p)
            bottom = rig.page.evaluate(bottom_js)
            check(bottom <= h, f'{style} {w}x{h}: overflows ({bottom:.0f} of {h})')
            check(bottom >= floor * h, f'{style} {w}x{h}: content ends at {bottom:.0f} of {h} (< {floor:.0%})')
            t = rig.text_bounds()
            check(not t['problems'], f'{style} {w}x{h}: {t["problems"][:3]}')
            out.append(f'{style} {w}x{h} {bottom:.0f} ({bottom / h:.0%})')
    return '; '.join(out)


TWIN_GEOM_JS = """() => Array.from(document.querySelectorAll('.tb-abc-twin-row')).map(r => {
  const rb = r.getBoundingClientRect();
  const lines = Array.from(r.querySelectorAll('.tb-abc-twin-line')).map(l => {
    const t = l.querySelector('.tb-abc-twin-track').getBoundingClientRect(), lab = l.querySelector('.tb-abc-twin-label'), b = lab.getBoundingClientRect();
    const lh = parseFloat(getComputedStyle(lab).fontSize) * 1.25;
    return { track: t.width, tTop: t.top, tBottom: t.bottom, label: lab.textContent, lTop: b.top, lines: Math.round(b.height / lh) };
  });
  return { row: rb.width, lines };
})"""


@case('F05', 'L5 Twin: tracks keep at least 40% of the row; a label that cannot fit beside its track goes under it, on one line')
def f05(rig):
    rows = pareto_rows()
    out = []
    for w, h, font in ((720, 560, 36), (240, 520, 36), (360, 520, 20), (1024, 560, 12)):
        p = rig.mount(rows, abc_objects('twin', timeBreakdownStyle={'categoryFontSize': font}), vp=(w, h))
        healthy(p)
        g = rig.page.evaluate(TWIN_GEOM_JS)
        under = 0
        for r in g:
            for ln in r['lines']:
                check(ln['track'] >= 0.4 * r['row'] - 0.5, f'{w} f{font}: track {ln["track"]:.0f}px of a {r["row"]:.0f}px row (< 40%)')
                check(ln['lines'] == 1, f'{w} f{font}: label "{ln["label"]}" wraps onto {ln["lines"]} lines')
                if ln['lTop'] >= ln['tBottom'] - 0.5:
                    under += 1
            check(abs(r['lines'][0]['track'] - r['lines'][1]['track']) <= 1, f'{w} f{font}: value and item tracks differ {r["lines"][0]["track"]:.0f}/{r["lines"][1]["track"]:.0f}')
        t = rig.text_bounds()
        check(not [x for x in t['problems'] if not x.startswith('clipped-y')], f'{w} f{font}: {t["problems"][:3]}')
        if (w, font) == (1024, 12):
            check(under == 0, f'1024 f12: {under} labels left their track line (wide cards keep them beside)')
        out.append(f'{w} f{font}: min track {min(ln["track"] for r in g for ln in r["lines"]):.0f}px of {g[0]["row"]:.0f}px row, {under} labels under their track')
    return '; '.join(out)




# ─── X: Codex re-review residuals (round 3) ─────────────────────────

@case('X01', 'X1 cut-offs: distinct boundaries never merge (30,000 equal values, subnormal totals); known resolution limit')
def x01(rig):
    ones = rows_of([1] * 30000)
    tiny = rows_of([5e-324, 5e-324])
    r = pure([
        {'fn': 'classifyAbc', 'args': [ones, 0, dict(DEFAULTS, rule='before', aCut=80.0000000001)]},
        {'fn': 'classifyAbc', 'args': [ones, 0, dict(DEFAULTS, rule='after', aCut=79.9999999999)]},
        {'fn': 'classifyAbc', 'args': [tiny, 0, dict(DEFAULTS, rule='after')]},
        {'fn': 'classifyAbc', 'args': [ones, 0, dict(DEFAULTS, rule='before', aCut=80 + 1e-12)]},
        {'fn': 'classifyAbc', 'args': [ones, 0, dict(DEFAULTS, rule='before', aCut=80 + 1e-13)]},
        {'fn': 'classifyAbc', 'args': [ones, 0, dict(DEFAULTS, rule='before', aCut=80)]},
    ])
    by = [{row['index']: row['cls'] for row in m['rows']} for m in r]
    check(by[0][24000] == 'A', f'before, aCut 80.0000000001: rank 24,001 is {by[0][24000]}, expected A')
    check(by[1][23999] == 'B', f'after, aCut 79.9999999999: rank 24,000 is {by[1][23999]}, expected B')
    tiny_cls = by[2][0] + by[2][1]
    check(tiny_cls == 'AC', f'[MIN_VALUE, MIN_VALUE] after 80/95: {tiny_cls}, expected AC')
    check(by[3][24000] == 'A', f'aCut 80 + 1e-12 at 30,000 rows: rank 24,001 is {by[3][24000]} (should be distinguished)')
    # the stated limit: a cut-off 1e-13 points from an exact tie is treated as the tie
    check(by[4][24000] == 'B' and by[5][24000] == 'B' and by[5][23999] == 'A', f'aCut 80 + 1e-13 / exactly 80: ranks 24,000/24,001 {by[5][23999]}{by[5][24000]}, +1e-13 {by[4][24000]}')
    return ('30,000 x 1: before aCut 80.0000000001 -> rank 24,001 A; after aCut 79.9999999999 -> rank 24,000 B; '
            '[MIN_VALUE, MIN_VALUE] after -> A,C; 80 + 1e-12 distinguished, 80 + 1e-13 reads as the exact tie (limit 16 ulp of the compared quantity)')


@case('X02', 'X2 rule text states the configured cut-off precision; only on-chart cut labels round')
def x02(rig):
    data = [{'category': 'p', 'total': 80.02}, {'category': 'q', 'total': 19.98}]
    m = classify([80.02, 19.98], rule='before', aCut=80.04, bCut=95)
    check(classes_by_index(m, 2) == 'AA', f'precondition: [80.02, 19.98] before 80.04 -> {classes_by_index(m, 2)}')
    p = rig.mount(data, abc_objects('rows', abcSettings={'aCut': 80.04, 'bCut': 95}), vp='wide')
    healthy(p)
    tip = dict(rig.act(0, 'mousemove')['tip'][0]['items'])
    rule = tip.get(STR['Abc_Tip_Rule'], '')
    check('80.04%' in rule and '95%' in rule, f'rule tooltip {rule!r}')
    ticks = rig.page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-scale-tick')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.textContent)")
    long_ = {'aCut': 33.3333333333, 'bCut': 66.6666666667}
    rules = []
    for style in ('split', 'rows', 'twin'):
        p = rig.mount(pareto_rows(), abc_objects(style, abcSettings=long_), vp=(240, 520))
        healthy(p)
        t = rig.text_bounds()
        check(not t['problems'], f'{style} 240 long cut-offs: {t["problems"][:3]}')
        check(not re.findall(r'\d+\.\d{2,}%', p['text']), f'{style}: on-chart cut-off with 2+ decimals')
        r = dict(rig.act(0, 'mousemove')['tip'][0]['items']).get(STR['Abc_Tip_Rule'], '')
        check('33.3333333333%' in r and '66.6666666667%' in r, f'{style}: rule tooltip {r!r}')
        rules.append(r)
    # Y1: a non-zero cut-off never reads as 0, and one below 100 never reads as 100 (tooltip and AX description)
    # fix round 8 (T2): rule text prints through the shared formatter, whose exponent form is 1E-21 (was 1e-21)
    ends = []
    for a, b, want_a, want_b, want_cls in ((1e-21, 95, '1E-21%', '95%', 'AB'), (80, 99.99999999999999, '80%', '99.99999999999999%', 'AB')):
        m = classify([80, 20], rule='before', aCut=a, bCut=b)
        check(classes_by_index(m, 2) == want_cls, f'precondition: [80,20] before {a}/{b} -> {classes_by_index(m, 2)}')
        p = rig.mount([{'category': 'p', 'total': 80}, {'category': 'q', 'total': 20}], abc_objects('rows', abcSettings={'aCut': a, 'bCut': b}), vp='wide')
        healthy(p)
        r = dict(rig.act(0, 'mousemove')['tip'][0]['items']).get(STR['Abc_Tip_Rule'], '')
        check(want_a in r and want_b in r, f'aCut {a} bCut {b}: rule tooltip {r!r}')
        check(not re.search(r'(?<![\d.eE-])0%', r) and '100%' not in r, f'aCut {a} bCut {b}: rule reads 0% or 100%: {r!r}')
        descs = [d for _, d in ax_buttons(rig)]
        check(descs and all(want_a in d and want_b in d for d in descs), f'aCut {a} bCut {b}: AX description {descs[:1]}')
        ends.append(r)
    return (f'rule tooltip {rule!r} (on-chart ticks {ticks}); 33.3333333333/66.6666666667 at 240px in 3 styles: rule text exact, chart labels <= 1 decimal, 0 text problems; '
            f'tiny/near-100 cut-offs: {ends[0]!r}, {ends[1]!r} (tooltip and AX description)')


AX_JS_ROLES = ('button',)


def ax_buttons(rig):
    cdp = rig.page.context.new_cdp_session(rig.page)
    tree = cdp.send('Accessibility.getFullAXTree')['nodes']
    out = []
    for n in tree:
        if (n.get('role') or {}).get('value') in AX_JS_ROLES and not n.get('ignored'):
            out.append(((n.get('name') or {}).get('value', ''), (n.get('description') or {}).get('value', '')))
    return out


FOCUS_JS = """([i, how]) => {
  const r = TBH.instances.host.receipts, e = document.querySelectorAll('.tb-abc-mark')[i];
  const b = { s: r.tooltipShows.length, h: r.tooltipHides };
  if (how === 'focus') e.focus();
  else if (how === 'blur') e.blur();
  else e.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
  const rect = e.getBoundingClientRect();
  return { shows: r.tooltipShows.slice(b.s), hides: r.tooltipHides - b.h, rect: { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom }, active: document.activeElement === e };
}"""


@case('X04', 'X4 each mark describes the rule (and incomplete data) to assistive tech; keyboard focus opens the tooltip, blur/Escape hide it')
def x04(rig):
    rows = pareto_rows()
    out = []
    for style in ('split', 'rows', 'twin'):
        p = rig.mount(rows, abc_objects(style))
        healthy(p)
        rule = dict(rig.act(0, 'mousemove')['tip'][0]['items'])[STR['Abc_Tip_Rule']]
        btns = ax_buttons(rig)
        focusable = [i for i, m in enumerate(p['marks']) if m['tab'] >= 0]
        check(len(btns) == len(focusable), f'{style}: {len(btns)} buttons in the accessibility tree for {len(focusable)} focusable marks')
        first = focusable[0]
        check(all(rule in d for _, d in btns), f'{style}: descriptions {[d for _, d in btns][:2]} lack the rule {rule!r}')
        check(all(STR['Abc_Data_Complete'] not in d for _, d in btns), f'{style}: complete data should not be described')
        f = rig.page.evaluate(FOCUS_JS, [first, 'focus'])
        check(f['active'] and len(f['shows']) == 1, f'{style}: focus opened {len(f["shows"])} tooltips')
        items = dict(f['shows'][0]['items'])
        check(items.get(STR['Abc_Tip_Rule']) == rule, f'{style}: focus tooltip lacks the rule')
        x, y = f['shows'][0]['coordinates']
        check(f['rect']['left'] <= x <= f['rect']['right'] and f['rect']['top'] <= y <= f['rect']['bottom'] + 1, f'{style}: focus tooltip at {x},{y} outside the mark {f["rect"]}')
        b = rig.page.evaluate(FOCUS_JS, [first, 'blur'])
        check(b['hides'] >= 1, f'{style}: blur hid nothing')
        rig.page.evaluate(FOCUS_JS, [first, 'focus'])
        e = rig.page.evaluate(FOCUS_JS, [first, 'escape'])
        check(e['hides'] >= 1, f'{style}: Escape hid nothing')
        out.append(f'{style}: {len(btns)} described')
    p = rig.mount(rows, abc_objects('rows'), segment=True)
    healthy(p)
    btns = ax_buttons(rig)
    check(btns and all(STR['Abc_Data_Partial'] in d for _, d in btns), f'partial data not described: {[d for _, d in btns][:1]}')
    return '; '.join(out) + '; focus -> 1 host tooltip with the rule at the mark, blur and Escape hide it; partial data adds the Data line to every description'


@case('X05', 'X5 rowLimit: the ABC pane carries min 1 / max 500 validators; saved out-of-range values clamp, never an error state')
def x05(rig):
    rows = pareto_rows()
    p = rig.mount(rows, abc_objects('rows'))
    healthy(p)
    opts = rig.page.evaluate("""() => {
      let hit = null;
      const visit = v => { if (!v || typeof v !== 'object' || hit) return;
        const d = v.control && v.control.properties && v.control.properties.descriptor;
        if (d && d.propertyName === 'rowLimit') { hit = v.control.properties.options || null; return; }
        for (const c of Object.values(v)) visit(c); };
      visit(TBH.instances.host.visual.getFormattingModel());
      return hit; }""")
    check(opts and (opts.get('minValue') or {}).get('value') == 1 and (opts.get('maxValue') or {}).get('value') == 500, f'rowLimit validators {opts}')
    got = {}
    # fix round 4 (item 1): a short card shows fewer than the author's Rows (the rest fold; fix4 H01/H02),
    # so the clamped limit is read on a card tall enough to hold every row it allows
    for v in (0, -5, 2.5, 501, 30000):
        p = rig.mount(rows, abc_objects('rows', abcSettings={'rowLimit': v}), vp=(360, 1600))
        healthy(p)
        check(p['state'] is None and p['style'] == 'rows', f'rowLimit {v}: state {p["state"]}')
        got[v] = sum(1 for m in p['marks'] if (m.get('data') or {}).get('abcKind') == 'item')
    want = {0: 1, -5: 1, 2.5: 3, 501: len(rows), 30000: len(rows)}
    check(got == want, f'individual rows by saved rowLimit {got}, expected {want}')
    return f'pane options {opts}; saved rowLimit -> individual rows {got} (clamped to 1..500, rounded), no error state'



@case('X06', 'Y3 documented limit: inputs within ~1e-12 points of a cut-off may fall either side; misses stay within 2x the nominal 16-ulp bound')
def x06(rig):
    from fractions import Fraction
    values = [1e15] + [1] * 29999
    a, b = 1e-9, 99.99999999879869
    prod = pure([{'fn': 'classifyAbc', 'args': [rows_of(values), 0, dict(DEFAULTS, rule='before', aCut=a, bCut=b)]}])[0]
    want = ref.classify(values, rule='before', aCut=a, bCut=b)
    exact = [Fraction(int(v)) for v in values]
    total = sum(exact)
    before, dist = Fraction(0), {}
    for r in want['rows']:  # exact distance, in percentage points, of each row's running share from the nearer cut-off
        share = before * 100 / total
        dist[r['rank']] = min(abs(share - Fraction(a)), abs(share - Fraction(b)))
        before += exact[r['index']]
    nominal = 16 * 2 ** -52 * b   # ABC_CUT_ULPS x EPSILON x the larger compared side, in points
    misses = [(p['rank'], p['cls'], q['cls'], float(dist[p['rank']])) for p, q in zip(prod['rows'], want['rows']) if p['cls'] != q['cls']]
    check([p['rank'] for p in prod['rows']] == [q['rank'] for q in want['rows']], 'rank order differs from the reference')
    worst = max((d for *_, d in misses), default=0.0)
    check(worst <= 2 * nominal, f'{len(misses)} misses, worst {worst:.4g} points > 2 x nominal {nominal:.4g}: {misses[:3]}')
    return (f'[1e15, 29,999 x 1] before 1e-9/99.99999999879869: {len(misses)} rows differ from the exact reference '
            f'(e.g. {misses[:1]}), worst {worst:.4g} points = {worst / nominal:.3f} x nominal {nominal:.4g} (limit 2x)')



@case('X07', 'Z2 tied values rank by identity key in UTF-16 code-unit order (JavaScript <), in production and the reference')
def x07(rig):
    astral, private = '\U00010000', '\ue000'   # UTF-16: D800 DC00 < E000; code points: U+E000 < U+10000
    s = dict(DEFAULTS, aCut=40)
    prod = pure([{'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['astral', 'private']), 0, s], 'keyOf': [astral, private]},
                 {'fn': 'classifyAbc', 'args': [rows_of([50, 50], ['private', 'astral']), 0, s], 'keyOf': [private, astral]}])
    got = [[(r['label'], r['cls']) for r in m['rows']] for m in prod]
    want = [('astral', 'A'), ('private', 'B')]
    check(got[0] == want and got[1] == want, f'production order {got}, expected {want} (U+10000 first in UTF-16 order)')
    refs = [ref.classify([50, 50], ['astral', 'private'], keys=[astral, private], aCut=40),
            ref.classify([50, 50], ['private', 'astral'], keys=[private, astral], aCut=40)]
    rgot = [[(r['label'], r['cls']) for r in m['rows']] for m in refs]
    check(rgot[0] == want and rgot[1] == want, f'reference order {rgot}, expected {want}')
    return f'[50,50] keys U+10000 / U+E000, aCut 40: production and reference both rank U+10000 first (A) and U+E000 second (B), in either input order'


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
    prefixes = sorted({r['id'][0] for r in results}, key='BSLCRFXT'.find)
    groups = ', '.join(f"{g} {sum(1 for r in results if r['id'][0] == g and r['passed'])}/{sum(1 for r in results if r['id'][0] == g)}" for g in prefixes)
    print(f"ABC CASES: {passed}/{len(results)} passed ({groups})")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if passed == len(results) and results else 1)


if __name__ == '__main__':
    main()
