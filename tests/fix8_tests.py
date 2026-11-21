#!/usr/bin/env python3
"""Fix round 8 named cases. Each case was run red against the commit before its fix (tests/README.md, fix round 8).

  N02 T2  every printed number goes through the shared formatModelNumber: under de-DE no figure the visual derives itself
          (ABC shares, multiples, bounds, counts, rule cutoffs; Time breakdown delta chips and axis ticks) prints a point
          between digits, and with no model format an axis tick of 1000 or more prints no thousands separator (en-US)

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
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402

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
    p = rig.mount(TB_DECIMALS, {'timeBreakdownStyle': {'showDeltaChip': True}}, vp='wide', locale='de-DE')
    healthy(p)
    texts = all_texts(rig)
    bad = [t for t in texts if POINT_BETWEEN_DIGITS.search(t)]
    check(not bad, f'Time breakdown de-DE: {len(bad)} texts print a point between digits: {bad[:3]}')
    check(any('8,5' in t for t in texts), f'Time breakdown de-DE: total 8,5 not printed: {texts[:12]}')
    chips = [t for t in texts if re.fullmatch(r'[+−]\d+%', t)]
    check(chips, f'Time breakdown de-DE: no delta chip printed: {texts[:20]}')
    seen.append(f'Time breakdown de-DE: {len(texts)} texts, chips {chips}')
    p = rig.mount(TB_LARGE, {}, vp='wide')
    healthy(p)
    texts = all_texts(rig)
    ticks = [t for t in texts if re.fullmatch(r'\d{4,}', t)]
    grouped = [t for t in texts if GROUPED.search(t)]
    check(ticks, f'Time breakdown en-US, no format: no tick of 1000 or more printed: {texts[:20]}')
    check(not grouped, f'Time breakdown en-US, no format: thousands separators printed: {grouped[:4]}')
    seen.append(f'Time breakdown en-US no format: ticks {ticks}')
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
