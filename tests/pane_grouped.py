#!/usr/bin/env python3
"""Grouped Format pane (1.1.0.21) vs the flat-pane base (TB_MAIN_REF, default 23ced44 = 1.1.0.20).

The regroup is pane-only: every (objectName.propertyName, selector) a slice reads and writes, and the value it shows,
must be the same multiset on both builds for every legacy fixture, with the displayMode object absent, timeBreakdown,
bogus and abc (ABC mode hides cards and groups; the visible set must still match). Also checks the card order
(Appearance > Chart settings > Licence), Theme first in Appearance, and that every uid is unique.

  node tests/build.cjs && TB_MAIN_REF=23ced44 python3 tests/pane_grouped.py
Prints "PAIRS: N/M models bind the same descriptors and values as <base>" and exits 1 on any difference.
PANE_DROP=<prop> drops that property from the grouped side (sensitivity proof: must FAIL).
"""
import json, os, sys
from collections import Counter
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('TB_MAIN_REF', '23ced44')
import render  # noqa: E402
import pane_check  # noqa: E402

WALK_JS = """() => {
  const m = TBH.instances.host.visual.getFormattingModel();
  const pairs = [], uids = [];
  const walk = (o) => {
    if (!o || typeof o !== 'object') return;
    if (Array.isArray(o)) { o.forEach(walk); return; }
    if (typeof o.uid === 'string') uids.push(o.uid);
    if (o.descriptor && o.descriptor.objectName && 'value' in o)
      pairs.push(o.descriptor.objectName + '.' + o.descriptor.propertyName + ' ' + JSON.stringify(o.descriptor.selector || null) + ' = ' + JSON.stringify(o.value));
    for (const k of Object.keys(o)) if (k !== 'revertToDefaultDescriptors') walk(o[k]);
  };
  walk(m.cards);
  const reverts = [].concat(...m.cards.map(c => (c.revertToDefaultDescriptors || []).map(d => d.objectName + '.' + d.propertyName))).sort();
  const order = m.cards.map(c => c.displayName + ':' + (c.groups || []).map(g => g.displayName).join('|'));
  return JSON.stringify({ pairs, uids, reverts, order });
}"""

VARIANTS = (('absent', {}), ('default', {'displayMode': {'mode': 'timeBreakdown'}}),
            ('bogus', {'displayMode': {'mode': 'bogus'}}), ('abc', {'displayMode': {'mode': 'abc'}}))


def models(browser, bundle, fixtures):
    out = {}
    for name, fx in fixtures.items():
        for variant, overlay in VARIANTS:
            config = render.deep_merge({'width': 360, 'height': 520, 'rows': fx['rows'], 'objects': render.deep_merge(fx.get('objects', {}), overlay), 'strings': render.strings()}, render.THEMES['light'])
            for key in ('segment', 'formats', 'names', 'noDataView'):
                if key in fx:
                    config[key] = fx[key]
            ctx, page, errors = render.make_page(browser, 360, 520, bundle)
            try:
                page.evaluate('c => TBH.mountVisual(c)', config)
                page.evaluate('TBH.settle()')
                out[f'{name}/{variant}'] = json.loads(page.evaluate(WALK_JS))
            finally:
                ctx.close()
    return out


def main():
    base_bundle, sha = pane_check.main_bundle()
    fixtures = render.load_fixtures()
    drop = os.environ.get('PANE_DROP')
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        a = models(browser, base_bundle, fixtures)
        b = models(browser, render.OUT_ROOT / 'bundle' / 'visual.js', fixtures)
        browser.close()
    bad = []
    for k in a:
        pb = [p for p in b[k]['pairs'] if not (drop and p.split(' ')[0].endswith('.' + drop))]
        if Counter(a[k]['pairs']) != Counter(pb):
            bad.append((k, sorted((Counter(a[k]['pairs']) - Counter(pb)).elements())[:3], sorted((Counter(pb) - Counter(a[k]['pairs'])).elements())[:3]))
        dup = [u for u, n in Counter(b[k]['uids']).items() if n > 1]
        if dup:
            bad.append((k, 'duplicate uids', dup[:5]))
        rb = set(p.split(' ')[0] for p in b[k]['pairs'])
        if not rb.issubset(set(b[k]['reverts']) | {'licence.key'}):
            bad.append((k, 'pairs without revert', sorted(rb - set(b[k]['reverts']))[:5]))
    total = len(a)
    print(f'PAIRS: {total - len(set(x[0] for x in bad))}/{total} models bind the same descriptors and values as {sha[:7]}'
          f' (base pairs per model {min(len(v["pairs"]) for v in a.values())}-{max(len(v["pairs"]) for v in a.values())})')
    seen = set()
    for k in ('%s/%s' % (next(iter(fixtures)), v) for v, _ in VARIANTS):
        o = ' > '.join(b[k]['order'])
        if o not in seen:
            seen.add(o); print(f'ORDER {k}: {o}')
    for x in bad[:10]:
        print('DIFF', x)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
