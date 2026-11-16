#!/usr/bin/env python3
"""ABC layout sanity: for every style x theme x viewport x fixture, no two text boxes overlap, no text
leaves the card horizontally, no number/percentage is truncated, no negative/NaN/Infinity geometry.
Truncated category NAMES (ellipsis by design, full name in the tooltip) are counted, not failed.

  python3 tests/overlap_check.py [OUT.json]   (needs node tests/build.cjs first)
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402

JS = """() => {
  const root = document.querySelector('.tb-abc');
  const card = document.querySelector('.tb-abc-layer');
  if (!root) return { problems: ['no .tb-abc rendered'], texts: 0, truncatedNames: 0 };
  const cb = card.getBoundingClientRect();
  const problems = [];
  // the body's texts plus the layer's "Ranked by" caption (fix round 2: it sits above the body)
  const leaves = Array.from(root.querySelectorAll('*')).concat(Array.from(card.querySelectorAll('.tb-abc-source'))).filter(e =>
    Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim()));
  let truncatedNames = 0;
  const boxes = [];
  for (const e of leaves) {
    const r = e.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.left < cb.left - 0.5 || r.right > cb.right + 0.5) problems.push('clipped-x "' + e.textContent.slice(0, 24) + '"');
    const truncated = e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow === 'hidden';
    if (truncated) {
      if (e.classList.contains('tb-abc-name')) truncatedNames++;
      else problems.push('truncated "' + e.textContent.slice(0, 24) + '"');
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
    if (w > 1 && h > 1) problems.push('overlap "' + ea.textContent.slice(0, 20) + '" x "' + eb.textContent.slice(0, 20) + '"');
  }
  for (const e of root.querySelectorAll('[style]')) {
    const s = e.getAttribute('style');
    if (/NaN|Infinity/.test(s)) problems.push('bad style ' + s.slice(0, 60));
    for (const m of s.matchAll(/(?:^|;)\\s*(width|left|flex-basis):\\s*(-[\\d.]+)/g)) problems.push('negative ' + m[1] + ' ' + m[2]);
    const r = e.getBoundingClientRect();
    if (r.width < 0 || r.height < 0) problems.push('negative box');
  }
  if (/NaN|Infinity/.test(root.textContent)) problems.push('NaN/Infinity in text');
  return { problems, texts: boxes.length, truncatedNames };
}"""


def fixtures():
    rows = pareto_rows()
    long_rows = [dict(r, category=r['category'] + ' — Regional Distribution Partner Network') for r in rows]
    return {
        'pareto': ({'rows': rows}, {}),
        'crossing-90-10': ({'rows': [{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}]}, {}),
        'exact-80-15-5': ({'rows': [{'category': 'r0', 'total': 80}, {'category': 'r1', 'total': 15}, {'category': 'r2', 'total': 5}]}, {}),
        'one-item': ({'rows': [{'category': 'Only', 'total': 7}]}, {}),
        'long-names-font16': ({'rows': long_rows}, {'timeBreakdownStyle': {'categoryFontSize': 16, 'valueUnit': 'ratings'}}),
        'tiny-tail': ({'rows': [{'category': f'c{i}', 'total': (100000 if i == 0 else 1)} for i in range(30)]}, {}),
    }


def main():
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    with sync_playwright() as runner:
      # fix round 1: a second pass with real (classic) scrollbars, adding a 200x150 card that
      # must scroll, so a scrollbar's width is part of what the layout is checked against
      for real in (False, True):
        launch = {'ignore_default_args': ['--hide-scrollbars']} if real else {}
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'], **launch)
        for style in ('split', 'rows', 'twin'):
            for fname, (fixture, extra) in fixtures().items():
                for theme in ('light', 'dark', 'hc'):
                    for vp in (('narrow', 'wide', 'scroll') if real else ('narrow', 'wide')):
                        width, height = render.VIEWPORTS[vp] if vp != 'scroll' else (200, 150)
                        objects = render.deep_merge(abc_objects(style), extra)
                        config = render.deep_merge({'width': width, 'height': height, 'rows': fixture['rows'], 'objects': objects, 'strings': render.strings()}, render.THEMES[theme])
                        context, page, errors = render.make_page(browser, width, height, bundle)
                        try:
                            page.evaluate('c => TBH.mountVisual(c)', config)
                            page.evaluate('TBH.settle()')
                            r = page.evaluate(JS)
                            results.append({'case': f'{"real__" if real else ""}{style}__{fname}__{theme}__{vp}', 'texts': r['texts'], 'truncatedNames': r['truncatedNames'], 'problems': r['problems'], 'pageErrors': errors})
                        finally:
                            context.close()
        browser.close()
    bad = [r for r in results if r['problems'] or r['pageErrors'] or r['texts'] == 0]
    print(f'{len(results)} cases, {len(bad)} with problems, truncated names (by design) in {sum(1 for r in results if r["truncatedNames"])} cases')
    for r in bad[:25]:
        print('PROBLEM', r['case'], r['problems'][:4], r['pageErrors'])
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else render.OUT_ROOT / 'overlap-check.json'
    out.write_text(json.dumps({'cases': len(results), 'withProblems': len(bad), 'results': results}, indent=1) + '\n')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
