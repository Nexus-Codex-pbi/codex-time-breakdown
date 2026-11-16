#!/usr/bin/env python3
"""Screenshot every ABC style in light, dark and high contrast at narrow and wide, plus edge states.

  python3 tests/abc_render.py [--out DIR]   (default $TB_OUT/abc-screenshots; needs node tests/build.cjs)
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402

HERE = Path(__file__).resolve().parent
STYLES = ('split', 'rows', 'twin')
THEMES = ('light', 'dark', 'hc')
VPS = ('narrow', 'wide')


def edge_cases():
    rows = pareto_rows()
    return {
        # host incompleteness marker + an excluded blank reading
        'partial-excluded': ({'rows': rows + [{'category': 'Blank reading', 'total': None}], 'segment': True}, abc_objects('rows')),
        # crossing example [90,10]: C empty
        'crossing-90-10-twin': ({'rows': [{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}]}, abc_objects('twin')),
        'crossing-90-10-split': ({'rows': [{'category': 'Big', 'total': 90}, {'category': 'Small', 'total': 10}]}, abc_objects('split')),
        # custom colours + explicit unit + bigger font
        'custom-colours': ({'rows': rows}, abc_objects('split', abcSettings={'aColor': {'solid': {'color': '#6b4fbb'}}, 'bColor': {'solid': {'color': '#c9b8ff'}}, 'cColor': {'solid': {'color': '#efeaff'}}}, timeBreakdownStyle={'valueUnit': 'ratings', 'categoryFontSize': 15})),
        'rows-limit-1': ({'rows': rows}, abc_objects('rows', abcSettings={'rowLimit': 1})),
        'negative-state': ({'rows': [{'category': 'a', 'total': 5}, {'category': 'b', 'total': -2}]}, abc_objects('split')),
        'title-dark-neon': ({'rows': rows}, abc_objects('twin', titleSettings={'showTitle': True, 'titleText': 'Publishers classed by share of ratings'}, codexTheme={'mode': 'neon'})),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(render.OUT_ROOT / 'abc-screenshots'))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    rows = pareto_rows()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        jobs = []
        for style in STYLES:
            for theme in THEMES:
                for vp in VPS:
                    jobs.append((f'{style}__{theme}__{vp}', {'rows': rows}, abc_objects(style), theme, vp))
        for name, (fixture, objects) in edge_cases().items():
            for theme in ('light', 'dark'):
                jobs.append((f'edge-{name}__{theme}__narrow', fixture, objects, theme, 'narrow'))
        # fix batch: font 36 at the wide and 720px cards, and every style on a 240px card
        for style in STYLES:
            jobs.append((f'font36-{style}__light__720x560', {'rows': rows}, abc_objects(style, timeBreakdownStyle={'categoryFontSize': 36}), 'light', (720, 560)))
            jobs.append((f'w240-{style}__light__240x520', {'rows': rows}, abc_objects(style), 'light', (240, 520)))
            jobs.append((f'w240-font36-{style}__light__240x520', {'rows': rows}, abc_objects(style, timeBreakdownStyle={'categoryFontSize': 36}), 'light', (240, 520)))
        jobs.append(('hc-yellow-rows__hc__wide', {'rows': rows, 'extra': {'hcForeground': '#ffff00', 'hcBackground': '#000000'}}, abc_objects('rows'), 'hc', 'wide'))
        for name, fixture, objects, theme, vp in jobs:
            r = render.render_case(browser, bundle, name, fixture, theme, vp, objects, out, png=True, dom_out=False, extra=fixture.get('extra'))
            results.append(r)
        browser.close()
    bad = [r for r in results if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed') or r.get('finished', 0) < 1]
    print(json.dumps({'screenshots': len(results), 'withFindings': len(bad), 'out': str(out)}))
    for r in bad:
        print('FINDING', json.dumps(r))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
