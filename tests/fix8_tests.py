#!/usr/bin/env python3
"""Fix round 8 named cases. Each case was run red against the commit before its fix (tests/README.md, fix round 8).

  N02 T2  every printed number goes through the shared formatModelNumber: under de-DE no figure the visual derives itself
          (ABC shares, multiples, bounds, counts, rule cutoffs; Time breakdown delta chips and axis ticks) prints a point
          between digits, and with no model format an axis tick of 1000 or more prints no thousands separator (en-US)
  N03 T3  a background the author set is drawn verbatim in every mode outside high contrast; author TEXT inks follow the
          owner ruling of 2026-11-23 (sweep 2): kept while they read at 4.5:1 on the mode surface, else the mode ink
  N06 S2  (sweep 2) forced Dark flips explicit #101018 title / category / total text to a light ink and keeps orange;
          forced Light flips explicit #f4f4f4 and orange (2.x:1 on Light) and keeps #9b2226; the segment (data) colours stay as set in every mode
  N04 T4  Shift-click adds to the selection like Ctrl-click (Time breakdown rows, ABC marks)
  N05 T5  the title keeps its place when yielding it gains rows only by cutting names (title-rung cut guard)
  N07     (desk4, the VW/AT Desktop restore class) a bookmark restore: the host hands back ids rebuilt from saved
          selectors, equal to the rows' ids with another getKey() text; exactly the restored rows (and ABC marks) stay
          at full strength, from the callback and again after an update with no click
  S01     (desk10b, owner ruling on 92833f2: "I'd rather it scroll with the last row partly cut, like Power BI's table")
          the sample's objects and three docks at 400x250, 300x200, 160x100 and 760x400: no "N more" / "N items" line;
          where the rows are taller than the card the scroll box scrolls, a row in view is partly cut at the bottom edge
          at 400x250 and 300x200 (no whole-row snap), and scrolled to the end the last row shows whole
  S02     (desk13) at 400x250, 300x200, 160x100 and 760x400 in the real-scrollbar page: no sideways scroll and no
          legend label past the scroll box's right edge (a shortened label carries its full text as a tooltip)

  python3 tests/fix8_tests.py [--only N02] [--json OUT]
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import abc_tests as at  # noqa: E402
import fix5_tests as f5  # noqa: E402
import fix6_tests as f6  # noqa: E402
from abc_fixtures import NAMES, abc_objects, pareto_rows  # noqa: E402

check, Fail, healthy = at.check, at.Fail, at.healthy
STR = render.strings()
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


# every text node in the page (SVG text and titles included), every aria-label and title attribute
ALL_TEXT_JS = r'''() => { const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const p = n.parentElement; if (!p || /^(SCRIPT|STYLE)$/.test(p.tagName)) continue;
    const t = n.textContent.trim(); if (t) out.push(t); }
  document.querySelectorAll('[aria-label], [title]').forEach(e => {
    for (const a of ['aria-label', 'title']) { const v = e.getAttribute(a); if (v) out.push(v); } });
  return out; }'''


def all_texts(rig, marks=None):
    texts = rig.page.evaluate(ALL_TEXT_JS)
    for _, items in (f5.tooltips(rig, marks) if marks else []):
        texts += [f'{k}: {v}' for k, v in items]
    return texts


# ─── N02 T2: every printed number through the shared formatter ───────

POINT_BETWEEN_DIGITS = re.compile(r'\d\.\d')
GROUPED = re.compile(r'\d,\d{3}(?!\d)')
TB_DECIMALS = [{'category': 'Dock A', 's1': 1.25, 's2': 2.5, 's3': 4.75, 'total': 8.5},
               {'category': 'Dock B', 's1': 0.75, 's2': 1.5, 's3': 2.25, 'total': 4.5},
               {'category': 'Dock C', 's1': 2.05, 's2': 1.1, 's3': 3.3, 'total': 6.45}]
TB_LARGE = [{'category': 'Dock A', 's1': 1200, 's2': 800, 's3': 1400, 'total': 3400},
            {'category': 'Dock B', 's1': 2600, 's2': 1300, 's3': 900, 'total': 4800},
            {'category': 'Dock C', 's1': 500, 's2': 300, 's3': 400, 'total': 1200}]


@case('N02', 'every printed number goes through the shared formatter (de-DE separators everywhere; no grouping on a tick with no format)')
def n02(rig):
    seen = []
    for style in ('rows', 'twin', 'split'):
        p = rig.mount(pareto_rows(40), abc_objects(style, abcSettings={'aCut': 72.5}), vp=(800, 500), locale='de-DE')
        healthy(p)
        texts = all_texts(rig, p['marks'])
        bad = [t for t in texts if POINT_BETWEEN_DIGITS.search(t)]
        check(not bad, f'ABC {style} de-DE: {len(bad)} texts print a point between digits (a site formatting on its own): {bad[:3]}')
        shares = [t for t in texts if re.search(r'\d,\d%', t)]
        check(shares, f'ABC {style} de-DE: no share printed with a decimal comma (the check would be vacuous)')
        rule = [t for t in texts if t.startswith(STR['Abc_Tip_Rule'])]
        check(rule and all('72,5' in t for t in rule), f'ABC {style} de-DE: rule text {rule[:1]} lacks the cutoff 72,5')
        if style == 'twin':
            mult = [t for t in texts if re.search(r'\d,\d+×', t)]
            check(mult, f'ABC twin de-DE: no multiple printed with a decimal comma: {[t for t in texts if "×" in t][:3]}')
        seen.append(f'{style}: {len(texts)} texts, e.g. {shares[0]!r}')
    # the segments and Total at a model format with decimals (with no format they print as rounded durations)
    p = rig.mount(TB_DECIMALS, {'timeBreakdownStyle': {'showDeltaChip': True}}, vp='wide', locale='de-DE',
                  formats={k: '0.00' for k in ('s1', 's2', 's3', 'total')})
    healthy(p)
    texts = all_texts(rig)
    bad = [t for t in texts if POINT_BETWEEN_DIGITS.search(t)]
    check(not bad, f'Time breakdown de-DE: {len(bad)} texts print a point between digits: {bad[:3]}')
    check(any('8,50' in t for t in texts), f'Time breakdown de-DE: total 8,50 not printed: {texts[:12]}')
    chips = [t for t in texts if re.fullmatch(r'[+−]\d+%', t)]
    check(chips, f'Time breakdown de-DE: no delta chip printed: {texts[:20]}')
    seen.append(f'Time breakdown de-DE: {len(texts)} texts, chips {chips}')
    # no model format at all (format None; the harness's default is '0')
    p = rig.mount(TB_LARGE, {}, vp='wide', formats={k: None for k in ('s1', 's2', 's3', 'total')})
    healthy(p)
    texts = all_texts(rig)
    ticks = [t for t in texts if re.fullmatch(r'\d{4,}', t)]
    grouped = [t for t in texts if GROUPED.search(t)]
    check(ticks, f'Time breakdown en-US, no format: no tick of 1000 or more printed: {texts[:20]}')
    check(not grouped, f'Time breakdown en-US, no format: thousands separators printed: {grouped[:4]}')
    seen.append(f'Time breakdown en-US no format: ticks {ticks}')
    return '; '.join(seen)


# ─── N03 T3: author colours verbatim in every mode outside high contrast ───────

AUTHOR = {'background': {'backgroundColor': {'solid': {'color': '#2d6a4f'}}, 'transparency': 0},
          'titleSettings': {'showTitle': True, 'titleText': 'Dock times', 'titleColor': {'solid': {'color': '#1d3557'}}},
          'timeBreakdownStyle': {'categoryColor': {'solid': {'color': '#ffd166'}}, 'totalColor': {'solid': {'color': '#1d3557'}}}}
PAINTED_JS = r"""() => { const css = e => e ? getComputedStyle(e).fill : null;
  const texts = {}; document.querySelectorAll('svg text').forEach(e => { const k = e.textContent.trim(); if (k && !(k in texts)) texts[k] = css(e); });
  return { bg: (document.querySelector('.time-breakdown-bg') || { getAttribute: () => null }).getAttribute('fill'),
           title: css(document.querySelector('.time-breakdown-title')), texts }; }"""


def rgb(text):
    """'#1d3557' / 'rgb(29, 53, 87)' / 'rgba(29,53,87,1)' -> (29, 53, 87) (alpha dropped, None when absent)"""
    if not text:
        return None
    if text.startswith('#'):
        return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(int(float(x)) for x in re.findall(r'[\d.]+', text)[:3])


def author_objects(mode, abc=False):
    o = json.loads(json.dumps(AUTHOR))
    if abc:
        o.update(abc_objects('rows'))
    o['codexTheme'] = {'mode': mode}
    return o


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def ratio(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def text_ink_ok(where, what, painted, author, surface, forced):
    """Automatic: the author's ink as set. Forced Light/Dark/Neon (owner ruling 2026-11-23, sweep 2): the author's ink
    while it reads at 4.5:1 on the surface it is painted on, else a mode ink that does (never the author's)."""
    if not forced or ratio(rgb(author), surface) >= 4.5:
        check(rgb(painted) == rgb(author), f'{where}: {what} painted {painted}, set {author} (reads {ratio(rgb(author), surface):.2f}:1)')
        return 'kept'
    check(rgb(painted) != rgb(author) and ratio(rgb(painted), surface) >= 4.5,
          f'{where}: {what} painted {painted}; set {author} reads {ratio(rgb(author), surface):.2f}:1, so a mode ink at 4.5:1 was due')
    return 'flipped'


@case('N03', 'a background the author set is drawn verbatim in Automatic, Light, Dark and Neon; author text inks are kept unless dark-on-dark / light-on-light in a forced mode (owner ruling 2026-11-23); high contrast replaces both')
def n03(rig):
    seen = []
    for mode in ('auto', 'light', 'dark', 'neon'):
        for abc in (False, True):
            p = rig.mount(pareto_rows(12) if abc else TB_LARGE, author_objects(mode, abc), vp=(600, 400))
            healthy(p)
            got = rig.page.evaluate(PAINTED_JS)
            where = f'{"ABC" if abc else "Time breakdown"} {mode}'
            check(rgb(got['bg']) == rgb('#2d6a4f'), f'{where}: background painted {got["bg"]}, set #2d6a4f')
            surface = rgb('#2d6a4f')
            t = text_ink_ok(where, 'title', got['title'], '#1d3557', surface, mode != 'auto')
            c = ''
            if not abc:
                c = text_ink_ok(where, 'category label', got['texts'].get('Dock A'), '#ffd166', surface, mode != 'auto')
            seen.append(f'{where}: bg {got["bg"]} title {got["title"]} ({t}){" category " + c if c else ""}')
    for abc in (False, True):
        p = rig.mount(pareto_rows(12) if abc else TB_LARGE, author_objects('dark', abc), theme='hc', vp=(600, 400))
        healthy(p)
        got = rig.page.evaluate(PAINTED_JS)
        where = f'{"ABC" if abc else "Time breakdown"} high contrast'
        check(rgb(got['bg']) == rgb('#000000'), f'{where}: background painted {got["bg"]}, the high-contrast background is #000000')
        check(rgb(got['title']) == rgb('#ffffff'), f'{where}: title painted {got["title"]}, the high-contrast foreground is #ffffff')
        seen.append(f'{where}: bg {got["bg"]} title {got["title"]}')
    return '; '.join(seen)


# ─── N06 (sweep 2): forced modes flip unreadable author TEXT; data colours stay as set ───────

N06_JS = r"""() => { const fill = e => e ? getComputedStyle(e).fill : null;
  let total = null; document.querySelectorAll('svg text').forEach(e => { if (e.textContent.replace(/\D/g, '') === '4800') total = fill(e); });
  const cat = Array.from(document.querySelectorAll('svg text')).find(e => e.textContent.trim() === 'Dock A');
  const segs = Array.from(document.querySelectorAll('svg path')).map(e => e.getAttribute('fill')).filter(f => f && f !== 'none');
  return { title: fill(document.querySelector('.time-breakdown-title')), category: fill(cat), total, segs }; }"""
N06_SEGS = {'segment1Color': '#101018', 'segment2Color': '#ff8c00', 'segment3Color': '#3a86ff'}


def n06_objects(mode, ink):
    return {'titleSettings': {'showTitle': True, 'titleText': 'Dock times', 'titleColor': {'solid': {'color': ink}}},
            'timeBreakdownStyle': dict({'categoryColor': {'solid': {'color': ink}}, 'totalColor': {'solid': {'color': ink}}},
                                       **{k: {'solid': {'color': v}} for k, v in N06_SEGS.items()}),
            'codexTheme': {'mode': mode}}


@case('N06', 'forced Dark flips explicit #101018 title / category / total text to a light ink, keeps explicit orange; forced Light flips explicit #f4f4f4 and orange, keeps #9b2226; segment colours stay as set')
def n06(rig):
    seen = []
    auto = None
    for mode, ink, flips in (('auto', '#101018', False), ('dark', '#101018', True), ('dark', '#ff8c00', False),
                             ('light', '#f4f4f4', True), ('light', '#ff8c00', True), ('light', '#9b2226', False)):
        # orange reads on Dark (kept) but not at 4.5:1 on the Light surface, so forced Light flips it (sweep 2 run)
        p = rig.mount(TB_LARGE, n06_objects(mode, ink), vp=(600, 400))
        healthy(p)
        got = rig.page.evaluate(N06_JS)
        where = f'Time breakdown {mode} ink {ink}'
        for what in ('title', 'category', 'total'):
            painted = rgb(got[what])
            check(painted is not None, f'{where}: no {what} text painted ({got})')
            if flips:
                check(painted != rgb(ink) and (ratio(painted, rgb(ink)) >= 4.5 or ink == '#ff8c00'),
                      f'{where}: {what} painted {got[what]}, set {ink} is {"dark-on-dark" if mode == "dark" else "light-on-light"}: a {"light" if mode == "dark" else "dark"} mode ink was due')
            else:
                check(painted == rgb(ink), f'{where}: {what} painted {got[what]}, set {ink} reads and stays')
        segs = sorted({rgb(x) for x in got['segs']} & {rgb(v) for v in N06_SEGS.values()})
        check(len(segs) == 3, f'{where}: segment fills {sorted(set(got["segs"]))[:8]} lost a set data colour {N06_SEGS}')
        if auto is None:
            auto = got['segs']
        check(got['segs'] == auto, f'{where}: segment fills differ from Automatic ({got["segs"][:6]} vs {auto[:6]})')
        seen.append(f'{where}: title {got["title"]} category {got["category"]} total {got["total"]}')
    return '; '.join(seen) + f'; segments {sorted(set(auto))}'


# ─── N04 T4: selection as in Power BI's own visuals ───────

TB_ACT = r"""([i, mods]) => { const r = TBH.instances.host.receipts; const b = r.selectCalls.length;
  const e = document.querySelectorAll('.time-breakdown-hit')[i]; const rect = e.getBoundingClientRect();
  e.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: rect.x + 2, clientY: rect.y + 2,
    ctrlKey: !!mods.ctrl, metaKey: !!mods.meta, shiftKey: !!mods.shift }));
  return r.selectCalls.slice(b); }"""


@case('N04', 'Shift-click adds to the selection like Ctrl-click (Time breakdown rows and ABC marks); a plain click replaces it')
def n04(rig):
    seen = []
    p = rig.mount(TB_LARGE, {}, vp='wide')
    healthy(p)
    for mods, multi in (({}, False), ({'shift': True}, True), ({'ctrl': True}, True)):
        calls = rig.page.evaluate(TB_ACT, [1, mods])
        check(len(calls) == 1 and calls[0]['multi'] is multi, f'Time breakdown click {mods or "plain"}: select calls {calls}, multi should be {multi}')
        seen.append(f'TB {list(mods) or ["plain"]}: multi {calls[0]["multi"]}')
    p = rig.mount(pareto_rows(12), abc_objects('rows'), vp=(600, 400))
    healthy(p)
    for mods, multi in (({}, False), ({'shift': True}, True), ({'ctrl': True}, True)):
        calls = rig.act(1, 'click', **mods)['select']
        check(len(calls) == 1 and calls[0]['multi'] is multi, f'ABC click {mods or "plain"}: select calls {calls}, multi should be {multi}')
        seen.append(f'ABC {list(mods) or ["plain"]}: multi {calls[0]["multi"]}')
    return '; '.join(seen)


# ─── N05 T5: the title-rung cut guard ───────

LONG_ROWS = [{'category': (NAMES[i % len(NAMES)] + ' and Associated Regional Holdings') if i % 2 else NAMES[i % len(NAMES)],
              'total': round(9000 * 0.8 ** i + 40 - i)} for i in range(12)]


@case('N05', 'the title keeps its place when yielding it gains rows only by cutting names (Rows, 140x120, long names): the title shows, no name is cut')
def n05(rig):
    seen = []
    for fs in (14, 20):
        p = rig.mount(LONG_ROWS, abc_objects('rows', titleSettings={'showTitle': True, 'titleText': 'Regional depots by value', 'titleFontSize': fs}),
                      vp=(140, 120))
        healthy(p)
        got = rig.page.evaluate("""() => { const t = document.querySelector('.time-breakdown-title');
          return { shown: !!t && getComputedStyle(t).display !== 'none' && t.textContent.length > 0,
                   yielded: !!document.querySelector('.tb-abc-title-sr') }; }""")
        text = rig.page.evaluate(at.TEXT_JS)
        check(got['shown'] and not got['yielded'], f'title {fs}px: the title yielded ({got}) although the rows it gains cut names')
        check(text['truncatedNames'] == 0, f'title {fs}px: {text["truncatedNames"]} names cut')
        seen.append(f'title {fs}px shown, names cut {text["truncatedNames"]}')
    return '; '.join(seen)


# ─── N07: bookmark restore (desk4) ───────

ROW_STATE_JS = r"""() => Array.from(document.querySelectorAll('g[data-key]')).map(g =>
  [g.getAttribute('data-key'), g.style.opacity || '', g.getAttribute('aria-selected')])"""
MARK_STATE_JS = r"""() => Array.from(document.querySelectorAll('.tb-abc-mark')).map(m =>
  [m.dataset.abcName, m.style.opacity || '', m.getAttribute('aria-pressed')])"""


@case('N07', 'a bookmark restore (ids rebuilt from saved selectors: equal identity, another getKey() text) dims exactly the rows and ABC marks it does not hold, from the callback and after an update with no click')
def n07(rig):
    seen = []
    p = rig.mount(TB_LARGE, {}, vp='wide')
    healthy(p)
    rig.page.evaluate('() => TBH.instances.host.receipts.hostRestore([1])')
    for when in ('after the restore callback', 'after an update with no click'):
        state = rig.page.evaluate(ROW_STATE_JS)
        want = [[k, '1' if k == 'cat:1' else '0.35', 'true' if k == 'cat:1' else 'false'] for k, _, _ in state]
        check(len(state) == 3 and state == want, f'Time breakdown {when}: rows {state}, want {want}')
        seen.append(f'TB {when}: {[s[1] for s in state]}')
        rig.page.evaluate('() => TBH.updateVisual("host", {})')
        rig.page.evaluate('() => TBH.settle()')
    p = rig.mount(pareto_rows(12), abc_objects('rows'), vp=(600, 400))
    healthy(p)
    rig.page.evaluate('() => TBH.instances.host.receipts.hostRestore([0])')
    for when in ('after the restore callback', 'after an update with no click'):
        marks = rig.page.evaluate(MARK_STATE_JS)
        on = [m for m in marks if m[2] == 'true']
        off = [m for m in marks if m[2] != 'true']
        check(len({m[0] for m in on}) == 1 and all(m[1] == '' for m in on) and off and all(m[1] == '0.35' for m in off),
              f'ABC {when}: held {on}, others {off[:3]} (want the one restored item held at full strength, every other mark at 0.35)')
        seen.append(f'ABC {when}: held {sorted({m[0] for m in on})}, dimmed {sum(1 for m in off if m[1] == "0.35")}/{len(off)}')
        rig.page.evaluate('() => TBH.updateVisual("host", {})')
        rig.page.evaluate('() => TBH.settle()')
    return '; '.join(seen)


# ─── S01: rows scroll, the last row in view partly cut (desk10b) ───────

SAMPLE_OBJECTS = {
    'titleSettings': {'titleText': 'CODEX TIME BREAKDOWN', 'showTitle': True, 'titleAlign': 'center'},
    'timeBreakdownStyle': {'showSegmentLabels': False, 'showLegend': True, 'deadTimeSegment': 'none', 'legendAlign': 'right',
                           'showTotalLabel': True, 'showDeltaChip': True, 'valueUnit': 'mins'},
    'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Hours', 'yAxisTitle': ''},
    'visualBorder': {'show': True, 'radius': 10},
}
SAMPLE_ROWS = [{'category': 'Standard Delivery', 's1': 30, 's2': 24, 's3': 12, 'total': 66},
               {'category': 'Express', 's1': 12, 's2': 18, 's3': 9, 'total': 39},
               {'category': 'Same Day', 's1': 5, 's2': 10, 's3': 6, 'total': 21}]
SCROLL_JS = r"""() => {
  const sc = document.querySelector('.time-breakdown-scroll');
  const box = sc.getBoundingClientRect();
  const bottom = box.top + sc.clientHeight;
  const rows = () => Array.from(document.querySelectorAll('g[data-key]')).map(g => {
    const r = g.getBoundingClientRect(); return {key: g.getAttribute('data-key'), top: r.top, bottom: r.bottom}; });
  const more = Array.from(document.querySelectorAll('svg text')).filter(t => t.classList.contains('tb-rows-more')
    || /^\d+ (more|items)$/.test(t.textContent.trim())).map(t => t.textContent);
  const before = rows();
  const cut = before.filter(r => r.top < bottom - 0.5 && r.bottom > bottom + 0.5).map(r => r.key);
  const scrolls = sc.scrollHeight > sc.clientHeight + 1;
  sc.scrollTop = sc.scrollHeight;
  const after = rows(), last = after[after.length - 1];
  const lastWhole = !!last && last.top >= box.top - 0.5 && last.bottom <= box.top + sc.clientHeight + 0.5;
  sc.scrollTop = 0;
  return {more, rows: before.length, scrolls, cut, lastWhole, scrollHeight: sc.scrollHeight, clientHeight: sc.clientHeight};
}"""


@case('S01', 'rows taller than the card scroll with the last row in view partly cut (no "N more" line); scrolled to the end the last row shows whole')
def s01(rig):
    seen = []
    # 400x225 and 300x150 put the card's bottom edge part-way down a row (rows sit at a fixed 68 px pitch), so a
    # partly cut row there proves no whole-row snap; 400x250 / 300x200 / 160x100 / 760x400 are the owner's sizes
    # (with this sample at 400x250 all three rows fit and only the axis scrolls; at 300x200 the edge falls between rows).
    for vp in ((400, 250), (300, 200), (160, 100), (760, 400), (400, 225), (300, 150)):
        p = rig.mount(SAMPLE_ROWS, SAMPLE_OBJECTS, vp=vp)
        healthy(p)
        r = rig.page.evaluate(SCROLL_JS)
        tag = f'{vp[0]}x{vp[1]}'
        check(not r['more'], f'{tag}: an overflow line {r["more"]} (owner ruling: scroll, not "N more")')
        check(r['rows'] == 3, f'{tag}: {r["rows"]} rows drawn, want all 3')
        if vp in ((400, 225), (300, 150), (400, 250), (300, 200), (160, 100)):
            check(r['scrolls'], f'{tag}: content {r["scrollHeight"]} px in {r["clientHeight"]} px does not scroll (this case needs an overflow)')
        if vp in ((400, 225), (300, 150)):
            check(r['cut'], f'{tag}: no row in view is partly cut at the bottom edge (whole-row snap)')
        if r['scrolls']:
            check(r['lastWhole'], f'{tag}: scrolled to the end, the last row does not show whole')
        seen.append(f'{tag}: content {r["scrollHeight"]}/{r["clientHeight"]} px, scrolls {r["scrolls"]}, cut {r["cut"]}, last whole at the end {r["lastWhole"]}')
    return '; '.join(seen)


LEGEND_JS = r"""() => { const sc = document.querySelector('.time-breakdown-scroll'); const r = sc.getBoundingClientRect();
  const leg = [...document.querySelectorAll('svg text')].filter(t => t.previousElementSibling && t.previousElementSibling.tagName === 'rect'
    && t.getAttribute('font-size') === '10px');
  return {sw: sc.scrollWidth, cw: sc.clientWidth, right: r.left + sc.clientWidth,
    legend: leg.map(t => { const b = t.getBoundingClientRect(); return {text: t.textContent, right: b.right, tip: t.querySelector('title')?.textContent || null}; })}; }"""


@case('S02', 'desk13: the legend never runs past the card edge and the card never scrolls sideways when the content fits')
def s02(rig):
    seen = []
    # desk13 (SB/desk10b tb-wip_400x250_light.png): at 400x250 the rows scroll, the real vertical scrollbar took 15 px
    # of the scroll box and the legend laid out at the full width ran under it ("At scen..."), with a sideways scroll.
    for vp in ((400, 250), (300, 200), (160, 100), (760, 400)):
        p = rig.mount(SAMPLE_ROWS, SAMPLE_OBJECTS, vp=vp)
        healthy(p)
        r = rig.page.evaluate(LEGEND_JS)
        tag = f'{vp[0]}x{vp[1]}'
        check(r['sw'] <= r['cw'], f'{tag}: the card scrolls sideways (content {r["sw"]} px in {r["cw"]} px)')
        for item in r['legend']:
            check(item['right'] <= r['right'] + 0.5, f'{tag}: legend "{item["text"]}" ends at {item["right"]:.0f} px, past the scroll box edge {r["right"]:.0f}')
            check(not item['text'].endswith('…') or bool(item['tip']), f'{tag}: legend "{item["text"]}" shortened with no tooltip')
        seen.append(f'{tag}: content {r["sw"]}/{r["cw"]} px wide, legend right edges {[round(i["right"]) for i in r["legend"]]} within {round(r["right"])}')
    return '; '.join(seen)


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
    print(f'FIX8 CASES: {passed}/{len(results)} passed')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == '__main__':
    main()
