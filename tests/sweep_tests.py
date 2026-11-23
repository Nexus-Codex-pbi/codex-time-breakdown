#!/usr/bin/env python3
"""Class-sweep cases (2026-11-23, Codex class sweep): a numeric Category prints through its column's model format, or
with no format through the shared formatter's General rule (formatModelNumber with no format), in the REPORT locale
(host.locale). Certified a802d97 printed String(): "1234.56789" and "1234.56" whatever the format or locale.

  python3 tests/sweep_tests.py [--bundle PATH] [--only C01,C02]

Each case runs under host locale en-US and de-DE:
  C01  Time breakdown, no format: the row label, the row tooltip "Category" line and the row's aria-label read
       "1234.568" / "1234,568" (and "2024"), never "1234.56789".
  C02  Time breakdown, model format: "0.0" -> "1234.6" / "1234,6"; "#,0" -> "1,234,567" / "1.234.567".
  C03  ABC (Rows style), Total binding and segment-sum binding, no format: every item mark's aria-label and text name
       the category as "1234.568" / "1234,568".
  C04  a text category prints as before (control): "Alpha" / "Bravo" in both locales.
Expected texts are literals (General per the owner ruling of 2026-11-23), never computed from the production module.
Prints "PASS <id> ..." / "FAIL <id> ..." and "SWEEP CASES: p/n passed"; exit 1 on a failure, 3 on a harness error.
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
from abc_fixtures import abc_objects  # noqa: E402

W, H = 760, 400
LOCALES = ('en-US', 'de-DE')
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


TEXTS_JS = """() => { const out = [];
  const walk = n => { if (n.nodeType === 3) { const t = n.textContent.trim(); if (t) out.push(t); return; }
    if (n.nodeType !== 1) return; if (n.tagName === 'STYLE' || n.tagName === 'SCRIPT') return;
    for (const c of n.childNodes) walk(c); };
  walk(document.getElementById('host'));
  const arias = Array.from(document.querySelectorAll('#host [aria-label]')).map(e => e.getAttribute('aria-label'));
  return {texts: out, arias}; }"""


def mount(b, bundle, rows, objects, locale, **extra):
    config = render.deep_merge({'width': W, 'height': H, 'rows': rows, 'objects': objects, 'strings': render.strings(),
                                'locale': locale}, render.THEMES['light'])
    config.update(extra)
    ctx, page, errors = render.make_page(b, W, H, bundle)
    page.evaluate('c => TBH.mountVisual(c)', config)
    page.evaluate('TBH.settle()')
    return ctx, page, errors


def tb_read(b, bundle, rows, locale, **extra):
    ctx, page, errors = mount(b, bundle, rows, {}, locale, **extra)
    got = page.evaluate(TEXTS_JS)
    tips = []
    rowsel = page.locator('.tb-row, g[role="option"]')
    for i in range(rowsel.count()):
        rowsel.nth(i).hover()
        page.evaluate('TBH.settle()')
        shows = page.evaluate('() => TBH.instances.host.receipts.tooltipShows')
        if shows:
            tips.append(dict(shows[-1]['items']).get('Category'))
    ctx.close()
    check(not errors, f'page errors {errors}')
    return got['texts'], got['arias'], tips


TB_NUM = [{'category': 1234.56789, 's1': 30, 's2': 20}, {'category': 2024, 's1': 10, 's2': 15}]


@case('C01', 'Time breakdown: a numeric category with no format prints as General in the report locale')
def c01(b, bundle):
    out = []
    for loc, want in zip(LOCALES, ('1234.568', '1234,568')):
        texts, arias, tips = tb_read(b, bundle, TB_NUM, loc, categoryNumeric=True, categoryFormat=None)
        check(want in texts and '2024' in texts, f'{loc}: row labels {[t for t in texts if t[:1].isdigit()][:8]} lack {want!r}')
        check('1234.56789' not in texts, f'{loc}: raw "1234.56789" still drawn')
        check(any(a.startswith(f'Category: {want},') or f'Category: {want}' in a for a in arias), f'{loc}: aria {arias[:4]}')
        check(want in tips and '2024' in tips, f'{loc}: tooltip Category lines {tips}')
        out.append(f'{loc} label/tooltip {want!r}')
    return '; '.join(out)


@case('C02', 'Time breakdown: a numeric category with a model format prints through it')
def c02(b, bundle):
    out = []
    for fmt, value, wants in (('0.0', 1234.56, ('1234.6', '1234,6')), ('#,0', 1234567, ('1,234,567', '1.234.567'))):
        rows = [{'category': value, 's1': 30}, {'category': 7, 's1': 10}]
        for loc, want in zip(LOCALES, wants):
            texts, arias, tips = tb_read(b, bundle, rows, loc, categoryNumeric=True, categoryFormat=fmt)
            check(want in texts, f'{loc} {fmt}: row labels {[t for t in texts if t[:1].isdigit()][:8]} lack {want!r}')
            check(want in tips, f'{loc} {fmt}: tooltip Category lines {tips}')
            check(any(f'Category: {want}' in a for a in arias), f'{loc} {fmt}: aria {arias[:4]}')
            out.append(f'{loc} {fmt} {want!r}')
    return '; '.join(out)


def abc_marks(b, bundle, rows, locale):
    ctx, page, errors = mount(b, bundle, rows, abc_objects('rows'), locale, categoryNumeric=True, categoryFormat=None)
    marks = page.evaluate("() => Array.from(document.querySelectorAll('.tb-abc-mark')).map(e => [e.getAttribute('aria-label') || '', e.textContent])")
    ctx.close()
    check(not errors, f'page errors {errors}')
    return marks


@case('C03', 'ABC Rows: numeric captions with no format print as General (Total and segment-sum bindings)')
def c03(b, bundle):
    out = []
    names = [1234.56789, 2024, 98765.4321, 5, 6]
    for binding, rows in (('total', [{'category': n, 'total': 100 - 10 * i} for i, n in enumerate(names)]),
                          ('segments', [{'category': n, 's1': 60 - 5 * i, 's2': 40 - 5 * i} for i, n in enumerate(names)])):
        for loc, want, want2 in zip(LOCALES, ('1234.568', '1234,568'), ('98765.432', '98765,432')):
            marks = abc_marks(b, bundle, rows, loc)
            labels = [a for a, _ in marks]
            check(any(a.startswith(want + ' (') and f'Category {want},' in a for a in labels), f'{binding} {loc}: mark names {labels[:6]} lack {want!r}')
            check(any(a.startswith(want2 + ' (') and f'Category {want2},' in a for a in labels), f'{binding} {loc}: mark names {labels[:6]} lack {want2!r}')
            check(not any('1234.56789' in a or '98765.4321' in a for a, _ in marks), f'{binding} {loc}: raw digits in {labels[:6]}')
            check(any(want in t for _, t in marks), f'{binding} {loc}: mark text lacks {want!r}')
            out.append(f'{binding} {loc} {want!r}')
    return '; '.join(out)


@case('C04', 'a text category prints as before (control)')
def c04(b, bundle):
    rows = [{'category': 'Alpha', 's1': 30}, {'category': 'Bravo', 's1': 10}]
    for loc in LOCALES:
        texts, arias, tips = tb_read(b, bundle, rows, loc)
        check('Alpha' in texts and 'Bravo' in texts and tips == ['Alpha', 'Bravo'], f'{loc}: {tips}')
    return 'Alpha/Bravo in both locales'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default='')
    ap.add_argument('--only', default='')
    args = ap.parse_args()
    bundle = Path(args.bundle) if args.bundle else render.OUT_ROOT / 'bundle' / 'visual.js'
    if not bundle.exists():
        print(f'ERROR: missing bundle {bundle}')
        sys.exit(3)
    only = [c for c in args.only.split(',') if c]
    passed = total = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for cid, title, fn in CASES:
            if only and cid not in only:
                continue
            total += 1
            try:
                print(f'PASS {cid} {title} :: {fn(b, bundle)}')
                passed += 1
            except AssertionError as e:
                print(f'FAIL {cid} {title} :: FAIL: {e}')
            except Exception as e:  # noqa: BLE001
                print(f'ERROR: {cid} {e}')
                b.close()
                sys.exit(3)
        b.close()
    print(f'SWEEP CASES: {passed}/{total} passed')
    sys.exit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
