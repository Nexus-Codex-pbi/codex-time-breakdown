#!/usr/bin/env python3
"""ABC rendered from the PACKAGED bundle (fix round 3, item 5).

3 styles (split, rows, twin) x light / dark / high contrast x 300x200 / 800x480, Pareto fixture, rendered from
  packaged  $TB_OUT/packaged/bundle/visual.js  (tests/packaged_bundle.py: content.js + content.css of the .pbiviz)
  harness   $TB_OUT/bundle/visual.js           (node tests/build.cjs: CSS only through src's own import)
Per case and bundle:
  stylesheet  the computed style of .tb-abc-layer is position:absolute and box-sizing:border-box, which only
              style/visual.less sets (an unstyled package fails here)
  overlap     tests/overlap_check.py's JS (no text overlap, no horizontal clip, no truncated number, no bad geometry)
  identity    packaged DOM and PNG bytes equal the harness's
Prints "PACKAGED_ABC: N/18 cases pass ..." and writes PNGs to $TB_OUT/packaged-abc/<bundle>/.
  bash tests/package_check.sh && python3 tests/packaged_bundle.py && node tests/build.cjs && python3 tests/packaged_abc.py
Exit 1 on any failed case; exit 2 (HARNESS ERROR) when a bundle is missing.
"""
import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402
from overlap_check import JS as OVERLAP_JS  # noqa: E402

STYLE_JS = """() => {
  const l = document.querySelector('.tb-abc-layer');
  if (!l) return null;
  const s = getComputedStyle(l);
  return { position: s.position, boxSizing: s.boxSizing };
}"""
SIZES = ((300, 200), (800, 480))
BUNDLES = {'packaged': render.OUT_ROOT / 'packaged' / 'bundle' / 'visual.js', 'harness': render.OUT_ROOT / 'bundle' / 'visual.js'}


def one(browser, bundle, style, theme, size, out):
    w, h = size
    name = f'{style}__{theme}__{w}x{h}'
    config = render.deep_merge({'width': w, 'height': h, 'rows': pareto_rows(), 'objects': abc_objects(style), 'strings': render.strings()}, render.THEMES[theme])
    ctx, page, errors = render.make_page(browser, w, h, bundle)
    try:
        page.evaluate('c => TBH.mountVisual(c)', config)
        page.evaluate('TBH.settle()')
        styled = page.evaluate(STYLE_JS)
        overlap = page.evaluate(OVERLAP_JS)
        dom = page.evaluate('tbSerialize()')
        out.mkdir(parents=True, exist_ok=True)
        shot = page.screenshot(path=str(out / f'{name}.png'))
        return {'case': name, 'styled': styled, 'problems': overlap['problems'], 'texts': overlap['texts'],
                'dom': hashlib.sha256(dom.encode()).hexdigest(), 'png': hashlib.sha256(shot).hexdigest(), 'pageErrors': list(errors)}
    except Exception as error:  # a render exception is a finding
        return {'case': name, 'exception': str(error), 'pageErrors': list(errors)}
    finally:
        ctx.close()


def main():
    for label, path in BUNDLES.items():
        if not path.exists():
            print(f'PACKAGED_ABC HARNESS ERROR: no {label} bundle at {path}')
            sys.exit(2)
    root = render.OUT_ROOT / 'packaged-abc'
    res = {k: {} for k in BUNDLES}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for label, path in BUNDLES.items():
            for style in ('split', 'rows', 'twin'):
                for theme in ('light', 'dark', 'hc'):
                    for size in SIZES:
                        r = one(browser, path, style, theme, size, root / label)
                        res[label][r['case']] = r
        browser.close()
    passed, lines = 0, []
    for name, p in res['packaged'].items():
        hb = res['harness'][name]
        why = []
        for label, r in (('packaged', p), ('harness', hb)):
            if r.get('exception') or r.get('pageErrors'):
                why.append(f'{label} error {r.get("exception") or r.get("pageErrors")}')
                continue
            if not r['styled'] or r['styled']['position'] != 'absolute' or r['styled']['boxSizing'] != 'border-box':
                why.append(f'{label} unstyled {r["styled"]}')
            if r['problems'] or r['texts'] == 0:
                why.append(f'{label} overlap {r["problems"][:3]} texts {r["texts"]}')
        if not why and (p['dom'] != hb['dom'] or p['png'] != hb['png']):
            why.append(f'packaged differs from harness (dom {p["dom"] == hb["dom"]}, png {p["png"] == hb["png"]})')
        if why:
            lines.append(f'  FAIL {name}: {"; ".join(why)}')
        else:
            passed += 1
    total = len(res['packaged'])
    print(f'PACKAGED_ABC: {passed}/{total} cases pass (stylesheet applied, overlap 0 problems, packaged == harness DOM + PNG)')
    for line in lines:
        print(line)
    (root / 'results.json').write_text(json.dumps(res, indent=1) + '\n')
    sys.exit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
